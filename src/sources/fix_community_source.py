"""FIX Trading Community and financial infrastructure directory sources."""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from src.sources.base import (
    BaseSource,
    classify_asset_buckets,
    classify_firm_types,
    clean_firm_name,
    extract_employee_count,
    infer_country_region,
)
from src.sources.models import LeadCandidate

logger = logging.getLogger("sta_leads.sources.fix")

FIX_MEMBER_URL = "https://www.fixtrading.org/member-firms/"
FINANCIAL_INFO_FORUM_URL = "https://www.financialinformationforum.com/membership"

# Curated evergreen industry participants (validated public firms)
CURATED_FIRMS = [
    {
        "firm_name": "Liquidnet",
        "website": "https://www.liquidnet.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Institutional block trading network focused on equities and ETF liquidity.",
        "sources": [("Liquidnet", "https://www.liquidnet.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "FlexTrade Systems",
        "website": "https://flextrade.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Vendor"],
        "summary": "Multi-asset EMS/OMS vendor serving broker-dealers and asset managers.",
        "sources": [("FlexTrade", "https://flextrade.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Itiviti",
        "website": "https://itiviti.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Vendor"],
        "summary": "Trading technology and connectivity vendor for capital markets firms.",
        "sources": [("Itiviti", "https://itiviti.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Blue Ocean ATS",
        "website": "https://www.blueocean-tech.io",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "Extended-hours US equity ATS operator.",
        "sources": [("Blue Ocean ATS", "https://www.blueocean-tech.io")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "MEMX",
        "website": "https://memx.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "US equities and options exchange operator (Members Exchange).",
        "sources": [("MEMX", "https://memx.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "MIAX Options",
        "website": "https://www.miaxoptions.com",
        "country_region": "United States",
        "asset_buckets": ["Options", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "Options exchange operator within Miami International Holdings.",
        "sources": [("MIAX Options", "https://www.miaxoptions.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Virtu Financial",
        "website": "https://www.virtu.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Electronic market maker and agency broker across global equities and derivatives.",
        "sources": [("Virtu", "https://www.virtu.com")],
        "employee_count": 900,
    },
    {
        "firm_name": "Jane Street",
        "website": "https://www.janestreet.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Quantitative trading firm and liquidity provider in equities, options, and ETFs.",
        "sources": [("Jane Street", "https://www.janestreet.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Optiver",
        "website": "https://www.optiver.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "Global market maker active in listed derivatives and ETF liquidity.",
        "sources": [("Optiver", "https://www.optiver.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Flow Traders",
        "website": "https://www.flowtraders.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "ETF-focused market maker with US and global presence.",
        "sources": [("Flow Traders", "https://www.flowtraders.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Citadel Securities",
        "website": "https://www.citadelsecurities.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Leading US market maker and wholesaler across equities and options.",
        "sources": [("Citadel Securities", "https://www.citadelsecurities.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "GTS",
        "website": "https://www.gtsx.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "Electronic market maker designated on US exchanges.",
        "sources": [("GTS", "https://www.gtsx.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Susquehanna International Group",
        "website": "https://sig.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Global quantitative trading firm and options market maker.",
        "sources": [("SIG", "https://sig.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Tradeweb Markets",
        "website": "https://www.tradeweb.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange", "Vendor"],
        "summary": "Electronic trading platform operator serving institutional markets.",
        "sources": [("Tradeweb", "https://www.tradeweb.com")],
        "employee_count": 1200,
    },
    {
        "firm_name": "MarketAxess",
        "website": "https://www.marketaxess.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange", "Vendor"],
        "summary": "Electronic trading platform for fixed income and expanding ETF workflows.",
        "sources": [("MarketAxess", "https://www.marketaxess.com")],
        "employee_count": 800,
    },
    {
        "firm_name": "SS&C Eze",
        "website": "https://www.ezesoft.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Vendor"],
        "summary": "Investment management and trading technology platform vendor.",
        "sources": [("SS&C Eze", "https://www.ezesoft.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Broadridge Financial Solutions",
        "website": "https://www.broadridge.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Vendor"],
        "summary": "Capital markets infrastructure and post-trade technology provider.",
        "sources": [("Broadridge", "https://www.broadridge.com")],
        "employee_count": 14000,
    },
    {
        "firm_name": "DTCC",
        "website": "https://www.dtcc.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Vendor"],
        "summary": "US post-trade clearing and settlement infrastructure provider.",
        "sources": [("DTCC", "https://www.dtcc.com")],
        "employee_count": 4000,
    },
    {
        "firm_name": "OCC",
        "website": "https://www.theocc.com",
        "country_region": "United States",
        "asset_buckets": ["Options", "ETF"],
        "firm_types": ["Exchange", "Vendor"],
        "summary": "Options Clearing Corporation — central counterparty for US listed options.",
        "sources": [("OCC", "https://www.theocc.com")],
        "employee_count": 700,
    },
    {
        "firm_name": "Cboe Global Markets",
        "website": "https://www.cboe.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "Major US exchange group for equities, options, and volatility products.",
        "sources": [("Cboe", "https://www.cboe.com")],
        "employee_count": 1500,
    },
    {
        "firm_name": "IMC Trading",
        "website": "https://www.imc.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "Global technology-driven market maker active in US equities and options.",
        "sources": [("IMC", "https://www.imc.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Hudson River Trading",
        "website": "https://www.hudsonrivertrading.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "Quantitative trading firm and US equities/options liquidity provider.",
        "sources": [("HRT", "https://www.hudsonrivertrading.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Tower Research Capital",
        "website": "https://www.tower-research.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker"],
        "summary": "Electronic trading firm providing liquidity across global equities.",
        "sources": [("Tower Research", "https://www.tower-research.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Peak6",
        "website": "https://peak6.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Technology and trading firm with Apex Clearing and options market-making units.",
        "sources": [("Peak6", "https://peak6.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "OneChronos",
        "website": "https://onechronos.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "US equities ATS using combinatorial auction market structure.",
        "sources": [("OneChronos", "https://onechronos.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Long-Term Stock Exchange",
        "website": "https://www.ltse.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "US national securities exchange focused on long-term company listings.",
        "sources": [("LTSE", "https://www.ltse.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Level ATS",
        "website": "https://www.levelats.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Exchange"],
        "summary": "US equities alternative trading system.",
        "sources": [("Level ATS", "https://www.levelats.com")],
        "employee_count_estimated": True,
    },
]


class FIXCommunitySource(BaseSource):
    name = "fix_community"

    def fetch_candidates(self) -> list[LeadCandidate]:
        candidates: list[LeadCandidate] = []
        candidates.extend(self._fetch_fix_directory())
        candidates.extend(self._curated_firms())
        return candidates

    def _curated_firms(self) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        for entry in CURATED_FIRMS:
            candidate = LeadCandidate(
                firm_name=entry["firm_name"],
                website=entry["website"],
                country_region=entry["country_region"],
                asset_buckets=list(entry["asset_buckets"]),
                firm_types=list(entry["firm_types"]),
                summary=entry["summary"],
                employee_count=entry.get("employee_count"),
                employee_count_estimated=entry.get("employee_count_estimated", False),
            )
            for src_name, src_url in entry["sources"]:
                candidate.add_source(src_name, src_url)
            results.append(candidate)
        return results

    def _fetch_fix_directory(self) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        try:
            response = self.client.get(FIX_MEMBER_URL)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "lxml")

            # Member firm names appear as link text and standalone text blocks.
            for anchor in soup.select("a[href*='/members/'], .member-name, h4, h5, .member-title"):
                text = anchor.get_text(" ", strip=True)
                if not text or "active " in text.lower() or len(text) > 80:
                    continue
                if re.match(r"^\d", text):
                    continue
                name = clean_firm_name(text)
                if len(name) < 3:
                    continue
                asset_buckets = classify_asset_buckets(text) or ["Equity"]
                firm_types = classify_firm_types(text) or ["Vendor"]
                emp_count, emp_est = extract_employee_count(text)
                candidate = LeadCandidate(
                    firm_name=name,
                    asset_buckets=asset_buckets,
                    firm_types=firm_types,
                    country_region=infer_country_region(text) or "Global",
                    employee_count=emp_count,
                    employee_count_estimated=emp_est or emp_count is None,
                    summary="FIX Trading Community member firm.",
                )
                candidate.add_source("FIX Trading Community", FIX_MEMBER_URL)
                results.append(candidate)
        except Exception as exc:
            logger.warning(
                "FIX directory fetch failed (site may block automation): %s", exc
            )
        return results
