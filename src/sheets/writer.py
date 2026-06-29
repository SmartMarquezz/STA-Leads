"""Convert scored leads into Google Sheets row payloads."""

from __future__ import annotations

from src.scoring.ranker import ScoredLead
from src.sheets.notes import build_lead_notes
from src.utils.timezone import get_run_date


def lead_to_row(scored: ScoredLead, *, timezone_name: str) -> list:
    candidate = scored.candidate
    notes = build_lead_notes(candidate)

    return [
        candidate.firm_name,
        candidate.linkedin_url,
        candidate.country_region,
        ", ".join(candidate.asset_buckets),
        ", ".join(candidate.firm_types),
        candidate.summary,
        "",
        get_run_date(timezone_name),
        notes,
        candidate.rationale,
        "",
    ]


def build_append_rows(
    net_new: list[ScoredLead],
    related: list[ScoredLead],
    *,
    timezone_name: str,
) -> list[list]:
    rows = [lead_to_row(s, timezone_name=timezone_name) for s in net_new]
    rows.extend(lead_to_row(s, timezone_name=timezone_name) for s in related)
    return rows
