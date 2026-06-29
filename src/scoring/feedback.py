"""Load Lead Status (Yes/No) feedback from Daily Leads to refine targeting."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from src.config.settings import LEAD_STATUS_COLUMN_INDEX
from src.sources.base import classify_asset_buckets, classify_firm_types

logger = logging.getLogger("sta_leads.scoring.feedback")

TOKEN_RE = re.compile(r"[a-z0-9]+")


@dataclass
class LeadFeedbackProfile:
    positive_firms: list[str] = field(default_factory=list)
    negative_firms: list[str] = field(default_factory=list)
    positive_tokens: set[str] = field(default_factory=set)
    negative_tokens: set[str] = field(default_factory=set)
    positive_asset_buckets: set[str] = field(default_factory=set)
    positive_firm_types: set[str] = field(default_factory=set)

    @property
    def has_feedback(self) -> bool:
        return bool(self.positive_firms or self.negative_firms)


def _tokens(*parts: str) -> set[str]:
    text = " ".join(p for p in parts if p).lower()
    return {t for t in TOKEN_RE.findall(text) if len(t) >= 4}


def _normalize_status(value: str) -> str:
    return (value or "").strip().lower()


def build_feedback_profile(rows: list[list[str]]) -> LeadFeedbackProfile:
    """Build targeting profile from sheet rows (no header)."""
    profile = LeadFeedbackProfile()

    for row in rows:
        row = row + [""] * (LEAD_STATUS_COLUMN_INDEX + 1 - len(row))
        firm_name = row[0].strip()
        status = _normalize_status(row[LEAD_STATUS_COLUMN_INDEX])
        if not firm_name or status not in {"yes", "no"}:
            continue

        summary = row[5].strip() if len(row) > 5 else ""
        buckets = row[3].strip() if len(row) > 3 else ""
        types = row[4].strip() if len(row) > 4 else ""
        tokens = _tokens(firm_name, summary, buckets, types)

        if status == "yes":
            profile.positive_firms.append(firm_name)
            profile.positive_tokens.update(tokens)
            profile.positive_asset_buckets.update(classify_asset_buckets(f"{summary} {buckets}"))
            profile.positive_firm_types.update(classify_firm_types(f"{summary} {types}"))
        else:
            profile.negative_firms.append(firm_name)
            profile.negative_tokens.update(tokens)

    if profile.has_feedback:
        logger.info(
            "Loaded lead feedback: %d Yes, %d No",
            len(profile.positive_firms),
            len(profile.negative_firms),
        )
    return profile
