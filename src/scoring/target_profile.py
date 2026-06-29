"""STA-specific lead targeting: ETF issuers first, deprioritize crowded segments."""

from __future__ import annotations

import re

from src.scoring.feedback import LeadFeedbackProfile
from src.sources.models import LeadCandidate

ETF_ISSUER_KEYWORDS = (
    "etf issuer",
    "etf sponsor",
    "etf provider",
    "etf manager",
    "exchange traded fund",
    "thematic etf",
    "index etf",
    "etf suite",
    "etf platform",
    "etf product",
)

ETF_ECOSYSTEM_KEYWORDS = (
    "authorized participant",
    "creation unit",
    "etf data",
    "etf analytics",
    "index provider",
    "etf distribution",
    "etf servicing",
)

CROWDED_SEGMENT_KEYWORDS = (
    "retail brokerage",
    "retail broker",
    "online broker",
    "clearing firm",
    "custody",
    "stock exchange group",
    "exchange operator",
    "options exchange",
    "clearing corporation",
)

LARGE_RETAIL_BROKERS = (
    "interactive brokers",
    "etrade",
    "e trade",
    "robinhood",
    "schwab",
    "fidelity",
    "td ameritrade",
    "webull",
)

MAJOR_EXCHANGES = (
    "london stock exchange",
    "nyse",
    "nasdaq",
    "cboe",
    "box exchange",
    "box options",
    "cme group",
    "ice ",
)


def _text_blob(candidate: LeadCandidate) -> str:
    return " ".join(
        [
            candidate.firm_name,
            candidate.summary,
            candidate.rationale,
            " ".join(candidate.asset_buckets),
            " ".join(candidate.firm_types),
        ]
    ).lower()


def is_etf_focused(candidate: LeadCandidate) -> bool:
    blob = _text_blob(candidate)
    has_etf_bucket = "ETF" in candidate.asset_buckets
    issuer_signal = any(kw in blob for kw in ETF_ISSUER_KEYWORDS)
    ecosystem_signal = any(kw in blob for kw in ETF_ECOSYSTEM_KEYWORDS)
    vendor_issuer = "Vendor" in candidate.firm_types and has_etf_bucket
    return has_etf_bucket and (issuer_signal or ecosystem_signal or vendor_issuer)


def is_crowded_segment(candidate: LeadCandidate) -> bool:
    blob = _text_blob(candidate)
    name = candidate.firm_name.lower()

    if any(marker in name for marker in LARGE_RETAIL_BROKERS):
        return True
    if any(marker in blob for marker in MAJOR_EXCHANGES):
        return True
    if "Exchange" in candidate.firm_types and "ETF" not in candidate.asset_buckets:
        return True
    if "Retail" in candidate.firm_types and not is_etf_focused(candidate):
        return True
    if any(kw in blob for kw in CROWDED_SEGMENT_KEYWORDS) and not is_etf_focused(candidate):
        return True
    return False


def feedback_adjustment(candidate: LeadCandidate, profile: LeadFeedbackProfile) -> tuple[float, list[str]]:
    if not profile.has_feedback:
        return 0.0, []

    score = 0.0
    reasons: list[str] = []
    blob = _text_blob(candidate)
    tokens = set(re.findall(r"[a-z0-9]+", blob))

    overlap_pos = tokens & profile.positive_tokens
    if overlap_pos:
        score += min(len(overlap_pos) * 4, 16)
        reasons.append(f"similar to Lead Status Yes firms ({len(overlap_pos)} signals)")

    overlap_neg = tokens & profile.negative_tokens
    if overlap_neg:
        score -= min(len(overlap_neg) * 5, 20)
        reasons.append(f"similar to Lead Status No firms ({len(overlap_neg)} signals)")

    bucket_overlap = set(candidate.asset_buckets) & profile.positive_asset_buckets
    if bucket_overlap:
        score += 6
        reasons.append(f"matches Yes asset buckets: {', '.join(sorted(bucket_overlap))}")

    type_overlap = set(candidate.firm_types) & profile.positive_firm_types
    if type_overlap and is_etf_focused(candidate):
        score += 8
        reasons.append(f"matches Yes firm types (ETF-focused): {', '.join(sorted(type_overlap))}")

    return score, reasons
