"""Shared HTTP client utilities and firm-name quality helpers."""

from __future__ import annotations

import re

import httpx

from src.config.settings import Settings

REJECT_FIRM_TOKENS = {
    "beyond",
    "boost",
    "your",
    "with",
    "not",
    "all",
    "how",
    "why",
    "what",
    "when",
    "where",
    "best",
    "top",
    "new",
    "latest",
    "guide",
    "tips",
    "trends",
    "market",
    "markets",
    "fixed",
    "income",
    "sleeve",
    "diversification",
    "strategies",
    "are",
    "the",
    "and",
    "for",
    "from",
    "into",
    "this",
    "that",
    "these",
    "those",
    "investors",
    "investment",
    "trading",
    "stock",
    "stocks",
    "authorized",
    "participant",
    "participants",
    "exchange",
    "traded",
    "funds",
    "fund",
    "daily",
    "digest",
    "financial",
    "services",
    "high",
    "frequency",
    "look",
    "ahead",
    "weekly",
    "recap",
    "external",
    "marketing",
    "add",
    "as",
    "heavy",
    "assets",
    "low",
    "quiet",
    "revival",
    "obsolescence",
    "rebalance",
    "june",
    "january",
    "february",
    "march",
    "april",
    "may",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "introduces",
    "prediction",
    "homes",
    "wind",
    "systems",
    "technology",
    "tech",
    "biotech",
    "active",
    "cash",
    "smid",
    "cap",
    "mid",
    "small",
    "large",
    "global",
    "us",
    "european",
    "asian",
}

JUNK_FIRM_EXACT = {
    "authorized participant",
    "authorized participants",
    "exchange-traded funds",
    "exchange traded funds",
    "exchange-traded fund",
    "high-frequency trading",
    "high frequency trading",
    "financial services",
    "daily digest",
    "market pulse",
    "fix protocol",
}

FIRM_SUFFIX_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z0-9&\-\']+(?:\s+[A-Z][A-Za-z0-9&\-\']+){0,5}\s+"
    r"(?:Securities|Capital|Financial|Markets|Exchange|Trading|Partners|"
    r"Advisors|Advisers|Management|Group|Holdings|Technologies|Systems|"
    r"Brokerage|Investments|Clearing|Global|Bank|Asset|Wealth|Execution|"
    r"ETFs?|Fintech|Liquidity|Custody|Clearinghouse))\b"
)


def build_http_client(settings: Settings) -> httpx.Client:
    return httpx.Client(
        timeout=settings.http_timeout_seconds,
        headers={"User-Agent": settings.http_user_agent},
        follow_redirects=True,
    )


def is_plausible_firm_name(name: str) -> bool:
    cleaned = re.sub(r"\s+", " ", name.strip())
    if len(cleaned) < 4 or len(cleaned) > 80:
        return False
    if cleaned.lower() in JUNK_FIRM_EXACT:
        return False
    tokens = cleaned.lower().split()
    if all(t in REJECT_FIRM_TOKENS for t in tokens):
        return False
    if tokens[0] in REJECT_FIRM_TOKENS:
        return False
    if FIRM_SUFFIX_PATTERN.search(cleaned):
        return True
    # Allow well-known short brands (all caps or single distinctive token)
    if cleaned.isupper() and 2 <= len(cleaned) <= 8:
        return True
    return len(tokens) >= 2 and not any(t in REJECT_FIRM_TOKENS for t in tokens[:2])
