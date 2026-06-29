"""FINRA and SEC public reference sources."""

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

logger = logging.getLogger("sta_leads.sources.regulatory")

FINRA_BROKER_LIST_URL = "https://brokercheck.finra.org/"
SEC_IAPD_SEARCH = "https://adviserinfo.sec.gov/"

# Known active broker-dealers and ATS operators from public regulatory context
REGULATORY_CURATED = [
    {
        "firm_name": "Robinhood Securities",
        "website": "https://robinhood.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Retail", "Broker-Dealer"],
        "summary": "Retail brokerage platform for equities, options, and ETFs.",
        "sources": [("FINRA BrokerCheck", "https://brokercheck.finra.org/")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Webull Financial",
        "website": "https://www.webull.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Retail", "Broker-Dealer"],
        "summary": "Retail trading platform offering US equities, options, and ETFs.",
        "sources": [("FINRA BrokerCheck", "https://brokercheck.finra.org/")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "tastytrade",
        "website": "https://tastytrade.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Retail", "Broker-Dealer"],
        "summary": "Options-focused retail broker-dealer with active trader platform.",
        "sources": [("FINRA BrokerCheck", "https://brokercheck.finra.org/")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "TradeStation Securities",
        "website": "https://www.tradestation.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Retail", "Broker-Dealer"],
        "summary": "Active-trader retail broker with equities, options, and ETF offerings.",
        "sources": [("FINRA BrokerCheck", "https://brokercheck.finra.org/")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "LPL Financial",
        "website": "https://www.lpl.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Broker-Dealer", "Retail"],
        "summary": "Large independent broker-dealer serving advisory and retail channels.",
        "sources": [("SEC/FINRA", "https://www.lpl.com")],
        "employee_count": 6000,
    },
    {
        "firm_name": "Pershing LLC",
        "website": "https://www.pershing.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Broker-Dealer", "Vendor"],
        "summary": "BNY Mellon clearing and custody broker-dealer infrastructure.",
        "sources": [("FINRA", "https://www.pershing.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Apex Clearing",
        "website": "https://apexclearing.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Broker-Dealer", "Vendor"],
        "summary": "Clearing and custody infrastructure for fintech and retail brokers.",
        "sources": [("Apex Clearing", "https://apexclearing.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "DriveWealth",
        "website": "https://drivewealth.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "ETF"],
        "firm_types": ["Broker-Dealer", "Vendor"],
        "summary": "Broker-dealer API infrastructure powering embedded investing.",
        "sources": [("DriveWealth", "https://drivewealth.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Interactive Brokers",
        "website": "https://www.interactivebrokers.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Retail", "Broker-Dealer"],
        "summary": "Global electronic broker serving active traders and institutional clients.",
        "sources": [("Interactive Brokers", "https://www.interactivebrokers.com")],
        "employee_count": 3000,
    },
    {
        "firm_name": "Wolverine Trading",
        "website": "https://www.wolve.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Market Maker", "Broker-Dealer"],
        "summary": "Chicago-based market maker active in equities and listed derivatives.",
        "sources": [("Wolverine Trading", "https://www.wolve.com")],
        "employee_count_estimated": True,
    },
]


class RegulatorySource(BaseSource):
    name = "regulatory"

    def fetch_candidates(self) -> list[LeadCandidate]:
        candidates: list[LeadCandidate] = []
        candidates.extend(self._curated_regulatory())
        candidates.extend(self._fetch_finra_reference())
        return candidates

    def _curated_regulatory(self) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        for entry in REGULATORY_CURATED:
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

    def _fetch_finra_reference(self) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        try:
            response = self.client.get(FINRA_BROKER_LIST_URL)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "lxml")
            for script in soup.find_all("script"):
                text = script.string or ""
                if "broker" not in text.lower():
                    continue
                for match in re.findall(r'"orgName"\s*:\s*"([^"]+)"', text):
                    name = clean_firm_name(match)
                    if len(name) < 4:
                        continue
                    candidate = LeadCandidate(
                        firm_name=name,
                        asset_buckets=["Equity", "Options", "ETF"],
                        firm_types=["Broker-Dealer"],
                        country_region="United States",
                        summary="Broker-dealer referenced in FINRA public data.",
                        employee_count_estimated=True,
                    )
                    candidate.add_source("FINRA", FINRA_BROKER_LIST_URL)
                    results.append(candidate)
        except Exception as exc:
            logger.warning("FINRA reference fetch failed: %s", exc)
        return results
