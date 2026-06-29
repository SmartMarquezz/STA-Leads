"""Build Notes column content for Daily Leads rows."""

from __future__ import annotations

import re

from src.sources.models import LeadCandidate


def build_lead_notes(candidate: LeadCandidate) -> str:
    parts: list[str] = []

    if candidate.is_related_entity and candidate.related_to:
        parts.append(
            f"Related entity (does not count toward daily 10). "
            f"Related to: {candidate.related_to}."
        )
    else:
        parts.append("Net-new lead (not on STA clients list).")

    if candidate.employee_count:
        parts.append(f"~{candidate.employee_count:,} employees (confirmed).")
    elif candidate.employee_count_estimated:
        parts.append("Employee count estimated 50+ based on public footprint (see Rationale).")

    if candidate.recent_visibility:
        parts.append("Recent industry visibility.")

    if candidate.summary:
        parts.append(candidate.summary.rstrip("."))

    if candidate.notes:
        parts.append(candidate.notes)

    return " ".join(parts)


def build_notes_from_sheet_row(
    *,
    firm_name: str,
    summary: str,
    rationale: str,
    existing_notes: str = "",
) -> str:
    """Reconstruct notes when backfilling from an existing sheet row."""
    parts: list[str] = []

    if existing_notes.strip():
        parts.append(existing_notes.strip())

    is_related = "Related entity" in existing_notes or "Related to:" in existing_notes
    if not is_related:
        parts.insert(0, "Net-new lead (not on STA clients list).")

    emp_match = re.search(r"Employee count:\s*(\d[\d,]*)", rationale)
    if emp_match:
        count = emp_match.group(1).replace(",", "")
        parts.append(f"~{int(count):,} employees (confirmed).")
    elif "Employee count estimated" in rationale or "estimated 50+" in rationale.lower():
        parts.append("Employee count estimated 50+ based on public footprint (see Rationale).")

    summary_clean = summary.strip().rstrip(".")
    if summary_clean and summary_clean not in " ".join(parts):
        parts.append(summary_clean)

    return " ".join(parts)
