"""Daily lead-generation pipeline orchestration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from src.config.settings import Settings, get_settings
from src.matching.dedupe import build_exclusion_set, find_related_entity, is_duplicate_firm
from src.risk.screening import screen_firm_risk
from src.scoring.feedback import build_feedback_profile
from src.scoring.ranker import ScoredLead, rank_candidates
from src.sheets.client import SheetsClient
from src.sheets.writer import build_append_rows
from src.sources.aggregator import gather_candidates
from src.sources.enrichment import CandidateEnricher, filter_valid_candidates
from src.sources.models import LeadCandidate
from src.notifications.email import send_daily_update_email
from src.utils.logging import setup_logging
from src.utils.timezone import get_run_date

logger = logging.getLogger("sta_leads.pipeline")


@dataclass
class RunStats:
    sources_queried: int = 0
    candidates_found: int = 0
    rejected_duplicates: int = 0
    rejected_risk: int = 0
    rejected_validation: int = 0
    appended_net_new: int = 0
    appended_related: int = 0
    append_reason: str = ""
    source_errors: list[str] = field(default_factory=list)


def run_daily_workflow(settings: Settings | None = None) -> RunStats:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    stats = RunStats()

    logger.info("=== STA Leads daily workflow started (dry_run=%s) ===", settings.dry_run)

    sheets = SheetsClient(settings)
    sheets.ensure_leads_sheet()

    exclusion_names = build_exclusion_set(
        sheets.read_client_firm_names()
        + sheets.read_sponsor_firm_names()
        + sheets.read_leads_firm_names()
    )
    feedback = build_feedback_profile(sheets.read_lead_feedback_rows())
    logger.info("Exclusion universe size: %d firm names", len(exclusion_names))

    candidates, gather_stats = gather_candidates(settings)
    stats.sources_queried = gather_stats.sources_queried
    stats.candidates_found = gather_stats.merged_candidates
    stats.source_errors = gather_stats.source_errors

    enricher = CandidateEnricher(settings)
    enriched: list[LeadCandidate] = []
    duplicate_rejects: list[LeadCandidate] = []
    related_entities: list[LeadCandidate] = []
    session_accepted_names: list[str] = []
    rows: list[list] = []

    try:
        for candidate in candidates:
            lookup_names = exclusion_names + session_accepted_names

            dup = is_duplicate_firm(
                candidate.firm_name,
                lookup_names,
                threshold=settings.fuzzy_match_threshold,
            )
            if dup.is_duplicate:
                stats.rejected_duplicates += 1
                logger.debug(
                    "Duplicate rejected: %s (%s -> %s)",
                    candidate.firm_name,
                    dup.match_type,
                    dup.matched_name,
                )
                duplicate_rejects.append(candidate)
                continue

            enricher.enrich(candidate)

            related = find_related_entity(
                candidate.firm_name,
                lookup_names,
                threshold=max(settings.fuzzy_match_threshold - 10, 70),
            )
            if related and related.matched_name:
                candidate.is_related_entity = True
                candidate.related_to = related.matched_name
                note = (
                    f"Related to existing STA firm '{related.matched_name}' "
                    f"(match={related.match_type}, score={related.score:.0f}). "
                    "Logged separately; does not count toward daily 10."
                )
                candidate.notes = note if not candidate.notes else f"{candidate.notes} | {note}"
                related_entities.append(candidate)
                continue

            risk = screen_firm_risk(
                candidate.firm_name,
                search_snippets=[candidate.summary, candidate.rationale],
            )
            if risk.disqualified:
                stats.rejected_risk += 1
                candidate.risk_flags.extend(risk.flags)
                logger.info("Risk rejected: %s (%s)", candidate.firm_name, risk.flags)
                continue
            if risk.notes:
                candidate.notes = " | ".join(risk.notes)

            enriched.append(candidate)
            session_accepted_names.append(candidate.firm_name)

        valid, rejected_validation = filter_valid_candidates(
            enriched,
            min_employees=settings.min_employee_count,
        )
        stats.rejected_validation = len(rejected_validation)

        ranked = rank_candidates(valid, settings, feedback=feedback)
        net_new_scored = ranked[: settings.max_daily_leads]
        related_scored = [ScoredLead(candidate=c, score=0, reasons=["related entity"]) for c in related_entities]

        import os

        skip_linkedin = os.getenv("SKIP_LINKEDIN_FINALIZE", "").strip().lower() in {"1", "true", "yes"}
        if skip_linkedin:
            logger.info("SKIP_LINKEDIN_FINALIZE set — appending without LinkedIn URL probing")
        else:
            for scored in net_new_scored:
                enricher.finalize_linkedin(scored.candidate)

        rows = build_append_rows(net_new_scored, related_scored, timezone_name=settings.timezone)
        stats.appended_net_new = len(net_new_scored)
        stats.appended_related = len(related_scored)
    finally:
        enricher.close()

    if stats.appended_net_new < settings.max_daily_leads:
        reasons = []
        if stats.rejected_duplicates:
            reasons.append(f"{stats.rejected_duplicates} duplicates")
        if stats.rejected_risk:
            reasons.append(f"{stats.rejected_risk} risk rejections")
        if stats.rejected_validation:
            reasons.append(f"{stats.rejected_validation} validation failures")
        if gather_stats.source_errors:
            reasons.append(f"{len(gather_stats.source_errors)} source errors")
        if not reasons:
            reasons.append("insufficient high-quality candidates after filtering")
        stats.append_reason = (
            f"Appended {stats.appended_net_new}/{settings.max_daily_leads} net-new leads. "
            f"Reasons: {', '.join(reasons)}."
        )
    else:
        stats.append_reason = f"Appended {stats.appended_net_new} net-new leads (target met)."

    if settings.dry_run:
        logger.info("DRY RUN: would append %d rows (%d net-new, %d related)", len(rows), stats.appended_net_new, stats.appended_related)
    else:
        if rows:
            sheets.append_leads(rows)
        if stats.appended_net_new > 0:
            send_daily_update_email(
                settings,
                net_new_count=stats.appended_net_new,
                related_count=stats.appended_related,
                run_date=get_run_date(settings.timezone),
            )

    logger.info("Sources queried: %d", stats.sources_queried)
    logger.info("Candidates found: %d", stats.candidates_found)
    logger.info("Rejected duplicates: %d", stats.rejected_duplicates)
    logger.info("Rejected risk: %d", stats.rejected_risk)
    logger.info("Rejected validation: %d", stats.rejected_validation)
    logger.info("Appended net-new: %d", stats.appended_net_new)
    logger.info("Appended related: %d", stats.appended_related)
    logger.info("Append summary: %s", stats.append_reason)
    logger.info("=== STA Leads daily workflow finished ===")

    return stats
