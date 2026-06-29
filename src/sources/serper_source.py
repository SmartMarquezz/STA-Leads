"""Optional Serper.dev web search enrichment (credit-efficient, junk-filtered)."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from urllib.parse import urlparse

from src.config.settings import Settings
from src.sources.base import (
    BaseSource,
    classify_asset_buckets,
    classify_firm_types,
    clean_firm_name,
    extract_employee_count,
    infer_country_region,
)
from src.sources.models import LeadCandidate
from src.utils.http import FIRM_SUFFIX_PATTERN, is_plausible_firm_name

logger = logging.getLogger("sta_leads.sources.serper")

# Rotating pool — only SERPER_MAX_QUERIES (default 2) run per day (~2 credits/day).
# ETF issuers and ETF ecosystem are the priority segment for STA.
SEARCH_QUERIES = [
    # ETF issuers (priority)
    "US ETF issuer sponsor firm thematic",
    "new ETF launch issuer United States 2026",
    "boutique ETF provider asset manager United States",
    "index ETF sponsor asset manager US",
    "ETF creation redemption authorized participant firm",
    # Industry news sites (user newsletters / inbox sources)
    "site:johnlothiannews.com broker dealer market maker",
    "site:marketsmedia.com equities ETF trading firm",
    "site:etftrends.com new ETF issuer sponsor",
    "site:etfstrategy.com ETF issuer launch",
    "site:finextra.com capital markets trading technology",
    "site:globalcustodian.com securities finance prime brokerage",
    "site:waterstechnology.com trading technology vendor",
    "site:thetrader.com equities trading broker",
    "site:nasdaq.com ETF issuer sponsor launch",
    "site:prnewswire.com ETF issuer asset management",
    "Clear Street prime brokerage clearing",
    "Archax digital asset exchange tokenization",
    "Hashdex ETF crypto asset manager",
    "Franklin Templeton ETF digital assets",
    "Tuttle Capital ETF issuer",
    "YieldMax ETF options income",
    "REX Shares ETF issuer",
    # Broader discovery
    "US equities options retail broker ETF platform",
    "FIX protocol trading technology vendor ETF",
    "institutional block trading equity ETF firm",
    "US alternative trading system ATS equities ETF",
    "clearing custody fintech broker dealer United States",
    "thematic ETF issuer launches new fund United States",
]

JUNK_TITLE_PATTERNS = [
    re.compile(r"^\[PDF\]", re.I),
    re.compile(r"^\[DOC\]", re.I),
    re.compile(r"^https?://", re.I),
    re.compile(r"\b(list|lists|directory|guide|paper|response|regulate|regulated)\b", re.I),
    re.compile(r"\b(part \d+|discussion paper|we regulate|authorised participants)\b", re.I),
    re.compile(r"\b(firms we|leading institutional|broker-dealer firms)\b", re.I),
    re.compile(r"\b(how to|what is|overview of|introduction to)\b", re.I),
    re.compile(r"\b(authorized participant|exchange.traded funds?|daily digest)\b", re.I),
]

GENERIC_DOMAINS = {
    "sec.gov",
    "finra.org",
    "investor.gov",
    "wikipedia.org",
    "linkedin.com",
    "youtube.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "reddit.com",
    "gov.uk",
    "centralbank.ie",
}


def _is_junk_title(title: str) -> bool:
    if not title or len(title) > 100:
        return True
    if title.count("|") >= 2 or title.count(" - ") >= 2:
        return True
    return any(p.search(title) for p in JUNK_TITLE_PATTERNS)


def _domain(link: str) -> str:
    try:
        host = urlparse(link).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return ""


def _is_generic_domain(link: str) -> bool:
    domain = _domain(link)
    if not domain:
        return True
    return any(domain == d or domain.endswith("." + d) for d in GENERIC_DOMAINS)


def _extract_firm_name(title: str, snippet: str, link: str) -> str | None:
    for text in (title, snippet):
        match = FIRM_SUFFIX_PATTERN.search(text)
        if match:
            name = clean_firm_name(match.group(1))
            if is_plausible_firm_name(name):
                return name

    if not _is_junk_title(title):
        for sep in (" | ", " - ", " – ", ": "):
            if sep in title:
                title = title.split(sep)[0].strip()
        name = clean_firm_name(title)
        if is_plausible_firm_name(name):
            return name

    domain = _domain(link)
    if domain and domain not in GENERIC_DOMAINS:
        slug = domain.split(".")[0]
        if len(slug) >= 4 and slug.isalpha():
            candidate = clean_firm_name(slug.replace("-", " ").title())
            if is_plausible_firm_name(candidate):
                return candidate

    return None


def _queries_for_today(settings: Settings) -> list[str]:
    if settings.serper_max_queries <= 0:
        return []
    day_index = datetime.now().timetuple().tm_yday
    count = min(settings.serper_max_queries, len(SEARCH_QUERIES))
    start = day_index % len(SEARCH_QUERIES)
    selected: list[str] = []
    for i in range(count):
        selected.append(SEARCH_QUERIES[(start + i) % len(SEARCH_QUERIES)])
    return selected


class SerperSearchSource(BaseSource):
    name = "serper_search"

    def fetch_candidates(self) -> list[LeadCandidate]:
        if not self.settings.serper_api_key:
            logger.info("Serper API key not configured; skipping web search source")
            return []
        if self.settings.serper_max_queries <= 0:
            logger.info("Serper disabled (SERPER_MAX_QUERIES=0); skipping web search source")
            return []

        queries = _queries_for_today(self.settings)
        logger.info(
            "Serper: running %d/%d queries (credit-efficient rotation)",
            len(queries),
            len(SEARCH_QUERIES),
        )

        candidates: list[LeadCandidate] = []
        for query in queries:
            try:
                candidates.extend(self._search(query))
            except Exception as exc:
                logger.warning("Serper search failed for '%s': %s", query, exc)
        return candidates

    def _search(self, query: str) -> list[LeadCandidate]:
        response = self.client.post(
            "https://google.serper.dev/search",
            headers={
                "X-API-KEY": self.settings.serper_api_key,
                "Content-Type": "application/json",
            },
            json={
                "q": query,
                "num": self.settings.serper_num_results,
                "gl": "us",
                "hl": "en",
            },
        )
        response.raise_for_status()
        payload = response.json()
        results: list[LeadCandidate] = []

        for item in payload.get("organic", []):
            title = item.get("title", "")
            snippet = item.get("snippet", "")
            link = item.get("link", "")

            if _is_generic_domain(link):
                continue

            content = f"{title} {snippet}"
            asset_buckets = classify_asset_buckets(content)
            firm_types = classify_firm_types(content)
            if not asset_buckets or not firm_types:
                continue

            name = _extract_firm_name(title, snippet, link)
            if not name or _is_junk_title(name):
                continue

            emp_count, emp_est = extract_employee_count(content)
            candidate = LeadCandidate(
                firm_name=name,
                website=link if not _is_generic_domain(link) else "",
                country_region=infer_country_region(content) or "United States",
                asset_buckets=asset_buckets,
                firm_types=firm_types,
                summary=snippet[:200] if snippet else title[:200],
                recent_visibility=True,
                employee_count=emp_count,
                employee_count_estimated=emp_est or emp_count is None,
            )
            candidate.add_source("Serper Web Search", link)
            results.append(candidate)

        logger.info("Serper query '%s' -> %d usable candidates", query, len(results))
        return results
