"""Lead scoring and ranking heuristics."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.config.settings import ASSET_BUCKETS, FIRM_TYPES, Settings
from src.scoring.feedback import LeadFeedbackProfile
from src.scoring.target_profile import (
    feedback_adjustment,
    is_crowded_segment,
    is_etf_focused,
)
from src.sources.models import LeadCandidate


@dataclass
class ScoredLead:
    candidate: LeadCandidate
    score: float
    reasons: list[str] = field(default_factory=list)
    etf_focused: bool = False


def _bucket_score(candidate: LeadCandidate) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    asset_hits = [b for b in candidate.asset_buckets if b in ASSET_BUCKETS]
    type_hits = [t for t in candidate.firm_types if t in FIRM_TYPES]

    if asset_hits:
        score += 15 * len(asset_hits)
        reasons.append(f"asset buckets: {', '.join(asset_hits)}")
    if type_hits:
        score += 15 * len(type_hits)
        reasons.append(f"firm types: {', '.join(type_hits)}")

    return score, reasons


def score_candidate(
    candidate: LeadCandidate,
    *,
    feedback: LeadFeedbackProfile | None = None,
) -> ScoredLead:
    score = 0.0
    reasons: list[str] = []
    etf_focused = is_etf_focused(candidate)

    bucket_score, bucket_reasons = _bucket_score(candidate)
    score += bucket_score
    reasons.extend(bucket_reasons)

    if etf_focused:
        score += 35
        reasons.append("ETF issuer / ETF ecosystem focus (priority segment)")
    elif "ETF" in candidate.asset_buckets:
        score += 12
        reasons.append("ETF asset bucket present")

    if is_crowded_segment(candidate):
        score -= 28
        reasons.append("crowded segment (exchange/retail/clearing — deprioritized)")

    if candidate.country_region and "united states" in candidate.country_region.lower():
        score += 20
        reasons.append("US-focused")
    elif candidate.country_region:
        score += 8
        reasons.append("global presence")

    source_count = len(candidate.sources)
    if source_count >= 3:
        score += 20
        reasons.append(f"{source_count} confirming sources")
    elif source_count == 2:
        score += 12
        reasons.append("2 confirming sources")
    elif source_count == 1:
        score += 5
        reasons.append("single source")

    if candidate.website:
        score += 10
        reasons.append("official website confirmed")

    if candidate.employee_count is not None:
        if candidate.employee_count >= 50:
            score += 15
            reasons.append(f"employee count {candidate.employee_count}")
        else:
            score -= 30
            reasons.append(f"below size threshold ({candidate.employee_count})")
    elif candidate.employee_count_estimated:
        score += 8
        reasons.append("employee count estimated 50+")
    else:
        score -= 10
        reasons.append("employee count unknown")

    if candidate.recent_visibility:
        score += 12
        reasons.append("recent industry visibility")

    if candidate.validation_notes:
        score += min(len(candidate.validation_notes) * 2, 10)

    if candidate.risk_flags:
        score -= 25 * len(candidate.risk_flags)
        reasons.append(f"risk flags: {', '.join(candidate.risk_flags)}")

    if candidate.is_related_entity:
        score -= 40
        reasons.append("related entity (non-counting)")

    if feedback:
        fb_score, fb_reasons = feedback_adjustment(candidate, feedback)
        score += fb_score
        reasons.extend(fb_reasons)

    return ScoredLead(candidate=candidate, score=score, reasons=reasons, etf_focused=etf_focused)


def select_daily_leads(
    candidates: list[LeadCandidate],
    settings: Settings,
    *,
    feedback: LeadFeedbackProfile | None = None,
) -> list[ScoredLead]:
    """Rank candidates with ETF-first quota, then fill remaining slots."""
    scored = [score_candidate(c, feedback=feedback) for c in candidates]
    scored.sort(key=lambda s: s.score, reverse=True)

    etf_pool = [s for s in scored if s.etf_focused]
    other_pool = [s for s in scored if not s.etf_focused]

    target = settings.max_daily_leads
    min_etf = min(settings.min_etf_leads, target)

    selected: list[ScoredLead] = []
    selected_ids: set[str] = set()

    for lead in etf_pool:
        if len(selected) >= min_etf:
            break
        key = lead.candidate.firm_name.lower()
        if key not in selected_ids:
            selected.append(lead)
            selected_ids.add(key)

    for lead in etf_pool + other_pool:
        if len(selected) >= target:
            break
        key = lead.candidate.firm_name.lower()
        if key not in selected_ids:
            selected.append(lead)
            selected_ids.add(key)

    return selected


def rank_candidates(
    candidates: list[LeadCandidate],
    settings: Settings | None = None,
    *,
    feedback: LeadFeedbackProfile | None = None,
) -> list[ScoredLead]:
    if settings is not None:
        return select_daily_leads(candidates, settings, feedback=feedback)
    scored = [score_candidate(c, feedback=feedback) for c in candidates]
    return sorted(scored, key=lambda s: s.score, reverse=True)
