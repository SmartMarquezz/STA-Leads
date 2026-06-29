"""Base source fetcher and shared classification helpers."""

from __future__ import annotations

import abc
import logging
import re
from typing import Iterable

from src.config.settings import ASSET_BUCKETS, FIRM_TYPES, Settings
from src.sources.models import LeadCandidate
from src.utils.http import build_http_client

logger = logging.getLogger("sta_leads.sources")

ASSET_KEYWORDS: dict[str, list[str]] = {
    "Equity": ["equity", "equities", "stock", "stocks", "cash equity", "single stock"],
    "Options": ["options", "option", "derivatives", "listed options", "equity options"],
    "ETF": ["etf", "etfs", "exchange traded fund", "exchange-traded fund", "exchange traded product"],
}

FIRM_TYPE_KEYWORDS: dict[str, list[str]] = {
    "Exchange": ["exchange", "stock exchange", "trading venue", "market operator", "listing venue"],
    "Market Maker": ["market maker", "liquidity provider", "designated market maker", "dmm", "lp"],
    "Retail": ["retail broker", "retail trading", "retail investor", "online broker", "retail brokerage"],
    "Vendor": ["vendor", "technology provider", "software", "platform provider", "market data", "oms", "ems"],
    "Broker-Dealer": ["broker-dealer", "broker dealer", "brokerage", "clearing broker", "introducing broker"],
}

US_REGION_HINTS = ("united states", "usa", "u.s.", "new york", "chicago", "boston", "us-based")
EMPLOYEE_PATTERNS = [
    re.compile(r"(\d{2,5})\+?\s*employees", re.I),
    re.compile(r"team of\s*(\d{2,5})", re.I),
    re.compile(r"(\d{2,5})\s*professionals", re.I),
    re.compile(r"(\d{2,5})\s*staff", re.I),
]


class BaseSource(abc.ABC):
    name: str = "base"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = build_http_client(settings)

    def close(self) -> None:
        self.client.close()

    @abc.abstractmethod
    def fetch_candidates(self) -> list[LeadCandidate]:
        raise NotImplementedError


def classify_asset_buckets(text: str) -> list[str]:
    text_lower = text.lower()
    hits = [bucket for bucket, keywords in ASSET_KEYWORDS.items() if any(k in text_lower for k in keywords)]
    return [b for b in ASSET_BUCKETS if b in hits]


def classify_firm_types(text: str) -> list[str]:
    text_lower = text.lower()
    hits = [ftype for ftype, keywords in FIRM_TYPE_KEYWORDS.items() if any(k in text_lower for k in keywords)]
    return [f for f in FIRM_TYPES if f in hits]


def infer_country_region(text: str) -> str:
    text_lower = text.lower()
    if any(h in text_lower for h in US_REGION_HINTS):
        return "United States"
    if "london" in text_lower or "uk" in text_lower or "united kingdom" in text_lower:
        return "United Kingdom"
    if "europe" in text_lower:
        return "Europe"
    if "canada" in text_lower or "toronto" in text_lower:
        return "Canada"
    if "asia" in text_lower or "hong kong" in text_lower or "singapore" in text_lower:
        return "Asia-Pacific"
    return ""


def extract_employee_count(text: str) -> tuple[int | None, bool]:
    for pattern in EMPLOYEE_PATTERNS:
        match = pattern.search(text)
        if match:
            count = int(match.group(1))
            return count, False

    text_lower = text.lower()
    size_signals = [
        "global firm",
        "leading provider",
        "thousands of employees",
        "hundreds of employees",
        "multi-national",
        "fortune 500",
        "publicly traded",
        "nasdaq listed",
        "nyse listed",
    ]
    if any(s in text_lower for s in size_signals):
        return None, True
    return None, False


def clean_firm_name(name: str) -> str:
    value = re.sub(r"\s+", " ", name.strip())
    value = re.sub(r"^[\-\*\d\.\)\(]+\s*", "", value)
    return value.strip(" ,.;:")


def merge_candidates(candidates: Iterable[LeadCandidate]) -> list[LeadCandidate]:
    merged: dict[str, LeadCandidate] = {}
    for candidate in candidates:
        key = candidate.firm_name.strip().lower()
        if not key:
            continue
        if key in merged:
            merged[key].merge(candidate)
        else:
            merged[key] = candidate
    return list(merged.values())


def validate_candidate(candidate: LeadCandidate, min_employees: int = 50) -> bool:
    from src.utils.http import is_plausible_firm_name

    if not candidate.firm_name or not is_plausible_firm_name(candidate.firm_name):
        candidate.validation_notes.append("implausible firm name")
        return False
    if not candidate.asset_buckets:
        candidate.validation_notes.append("missing asset bucket")
        return False
    if not candidate.firm_types:
        candidate.validation_notes.append("missing firm type")
        return False

    if candidate.employee_count is not None and candidate.employee_count < min_employees:
        candidate.validation_notes.append(f"employee count below {min_employees}")
        return False

    if candidate.employee_count is None and not candidate.employee_count_estimated:
        candidate.validation_notes.append("employee count not confirmed")
        return False

    return True
