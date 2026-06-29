"""Pluggable competitor discovery for STA sponsors."""

from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod

import httpx

from src.linkedin_agent.models import LeadInput
from src.sources.base import clean_firm_name
from src.utils.http import FIRM_SUFFIX_PATTERN, is_plausible_firm_name

logger = logging.getLogger("sta_leads.linkedin_agent.competitors")

SOURCE_PREFIX = "Competitor – "


def competitor_source_label(sponsor_name: str) -> str:
    return f"{SOURCE_PREFIX}{sponsor_name}"


# Curated fallback — swap or extend without code changes via JSON later.
STATIC_COMPETITOR_MAP: dict[str, list[str]] = {
    "FlexTrade": [
        "Itiviti", "SS&C Eze", "Bloomberg", "Charles River Development",
        "Liquidnet", "Trading Technologies", "ION Group",
    ],
    "FlexTrade Systems": ["Itiviti", "SS&C Eze", "Bloomberg", "Charles River Development"],
    "Webull": ["Robinhood", "tastytrade", "TradeStation", "Interactive Brokers", "Alpaca Markets"],
    "Cboe Global Markets": ["Nasdaq", "MEMX", "MIAX Options", "NYSE", "IEX"],
    "Cboe": ["Nasdaq", "MEMX", "MIAX Options", "NYSE"],
    "Nasdaq": ["Cboe Global Markets", "NYSE", "MEMX", "IEX", "MIAX Options"],
    "DTCC": ["Euroclear", "Clearstream", "Broadridge", "OCC"],
    "IMC Trading": ["Optiver", "Jane Street", "Virtu Financial", "Citadel Securities", "Flow Traders"],
    "Tradeweb Markets": ["MarketAxess", "Bloomberg", "Liquidnet", "Tradeweb"],
    "Blue Ocean Technologies": ["Blue Ocean ATS", "MEMX", "IEX", "OneChronos"],
    "Blue Ocean ATS": ["MEMX", "IEX", "OneChronos", "Level ATS"],
    "Clear Street": ["Pershing", "Apex Clearing", "Goldman Sachs Prime Services", "Wedbush"],
    "Marex": ["StoneX", "INTL FCStone", "ED&F Man", "GFF Brokers"],
    "Galaxy Digital": ["Coinbase Institutional", "Circle", "Anchorage Digital", "BitGo"],
    "zerohash": ["BitGo", "Fireblocks", "Copper", "Anchorage Digital"],
    "Digital Prime": ["Clear Street", "Apex Clearing", "DriveWealth", "Pershing"],
}


class CompetitorLookup(ABC):
    @abstractmethod
    def find_competitors(self, sponsor_name: str) -> list[str]:
        ...


class StaticCompetitorLookup(CompetitorLookup):
    def find_competitors(self, sponsor_name: str) -> list[str]:
        direct = STATIC_COMPETITOR_MAP.get(sponsor_name, [])
        if direct:
            return direct
        key = sponsor_name.split()[0]
        for name, competitors in STATIC_COMPETITOR_MAP.items():
            if name.lower().startswith(key.lower()) or key.lower() in name.lower():
                return competitors
        return []


class SerperCompetitorLookup(CompetitorLookup):
    def __init__(self, api_key: str, *, num_results: int = 8):
        self.api_key = api_key
        self.num_results = num_results
        self.client = httpx.Client(timeout=30)

    def close(self) -> None:
        self.client.close()

    def find_competitors(self, sponsor_name: str) -> list[str]:
        query = (
            f"{sponsor_name} competitors alternatives "
            f"capital markets trading broker exchange ETF"
        )
        try:
            response = self.client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
                json={"q": query, "num": self.num_results, "gl": "us", "hl": "en"},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            logger.warning("Serper competitor lookup failed for %s: %s", sponsor_name, exc)
            return []

        names: set[str] = set()
        for item in payload.get("organic", []):
            for text in (item.get("title", ""), item.get("snippet", "")):
                names.update(_extract_firm_names_from_text(text))
        return sorted(names)[:12]


class CompositeCompetitorLookup(CompetitorLookup):
    """Static map first, then Serper enrichment."""

    def __init__(self, static: StaticCompetitorLookup, serper: SerperCompetitorLookup | None):
        self.static = static
        self.serper = serper

    def close(self) -> None:
        if self.serper:
            self.serper.close()

    def find_competitors(self, sponsor_name: str) -> list[str]:
        names: list[str] = list(self.static.find_competitors(sponsor_name))
        if self.serper:
            for name in self.serper.find_competitors(sponsor_name):
                if name not in names:
                    names.append(name)
        deduped: list[str] = []
        seen: set[str] = set()
        sponsor_norm = re.sub(r"[^a-z0-9]+", "", sponsor_name.lower())
        for name in names:
            norm = re.sub(r"[^a-z0-9]+", "", name.lower())
            if norm == sponsor_norm or norm in seen:
                continue
            if not _is_valid_competitor_name(name, sponsor_name):
                continue
            seen.add(norm)
            deduped.append(name)
        return deduped[:15]


JUNK_COMPETITOR_TOKENS = {
    "algorithmic", "alternative", "trading", "income", "investments", "launches",
    "powers", "systems", "group", "holdings", "agency", "execution", "bank",
    "veterans", "education", "tools", "infrastructure", "advanced",
}


def _is_valid_competitor_name(name: str, sponsor_name: str) -> bool:
    if not name or not is_plausible_firm_name(name):
        return False
    lower = name.lower()
    if any(x in lower for x in (" stocks", " etfs", " options", " tools", " education", " across ", " launches ", " powers ")):
        return False
    if lower.startswith(("a ", "an ", "the ", "000", "& ")):
        return False
    if any(c in name for c in ("+", "…", "→")):
        return False
    tokens = lower.split()
    if len(tokens) > 5:
        return False
    if tokens[-1] in {"trading", "execution", "bank", "etf", "etfs"} and len(tokens) <= 2:
        return False
    if sum(1 for t in tokens if t in JUNK_COMPETITOR_TOKENS) >= 2 and not FIRM_SUFFIX_PATTERN.search(name):
        return False
    sponsor_tokens = set(re.sub(r"[^a-z0-9]+", " ", sponsor_name.lower()).split())
    name_tokens = set(re.sub(r"[^a-z0-9]+", " ", lower).split())
    if name_tokens and name_tokens <= sponsor_tokens:
        return False
    # Prefer names with a capital-markets suffix or 2+ distinctive tokens
    if not FIRM_SUFFIX_PATTERN.search(name) and len(tokens) < 2:
        return False
    return True


def _extract_firm_names_from_text(text: str) -> list[str]:
    names: list[str] = []
    for match in FIRM_SUFFIX_PATTERN.findall(text):
        name = clean_firm_name(match)
        if _is_valid_competitor_name(name, ""):
            names.append(name)
    return names


def build_competitor_lookup(mode: str, serper_api_key: str | None) -> CompetitorLookup:
    static = StaticCompetitorLookup()
    serper = SerperCompetitorLookup(serper_api_key) if serper_api_key else None
    if mode == "static":
        return static
    if mode == "serper":
        return serper or static
    return CompositeCompetitorLookup(static, serper)


def find_competitors_for_sponsors(
    sponsors: list[str],
    lookup: CompetitorLookup,
    *,
    existing_firm_norms: set[str] | None = None,
) -> list[LeadInput]:
    existing = existing_firm_norms or set()
    leads: list[LeadInput] = []

    for sponsor in sponsors:
        competitors = lookup.find_competitors(sponsor)
        if not competitors:
            logger.debug("No competitors found for sponsor: %s", sponsor)
            continue

        logger.info("Sponsor %s -> %d competitor candidates", sponsor, len(competitors))
        for firm_name in competitors:
            norm = re.sub(r"[^a-z0-9]+", "", firm_name.lower())
            sponsor_norm = re.sub(r"[^a-z0-9]+", "", sponsor.lower())
            if norm == sponsor_norm or norm in existing:
                continue
            if not _is_valid_competitor_name(firm_name, sponsor):
                continue
            leads.append(
                LeadInput(
                    firm_name=firm_name,
                    source=competitor_source_label(sponsor),
                    context=f"AI competitor of {sponsor}",
                    category=_infer_category(firm_name, sponsor),
                )
            )
    return leads


def _infer_category(firm_name: str, sponsor: str) -> str:
    combined = f"{firm_name} {sponsor}".lower()
    if any(x in combined for x in ("exchange", "cboe", "nasdaq", "nyse", "ats")):
        return "exchange"
    if any(x in combined for x in ("clear", "custod", "dtcc", "prime")):
        return "infra"
    if any(x in combined for x in ("crypto", "digital", "bitcoin", "token")):
        return "digital assets"
    if any(x in combined for x in ("broker", "webull", "robinhood", "retail")):
        return "broker"
    if any(x in combined for x in ("ems", "oms", "flextrade", "vendor", "technology")):
        return "vendor"
    return "capital markets"
