"""ETF ecosystem and exchange participant directory sources."""

from __future__ import annotations

import logging

from src.sources.base import BaseSource
from src.sources.models import LeadCandidate

logger = logging.getLogger("sta_leads.sources.etf_exchange")

ETF_EXCHANGE_CURATED = [
    {
        "firm_name": "Invesco Capital Management",
        "website": "https://www.invesco.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity", "Options"],
        "firm_types": ["Vendor"],
        "summary": "Major ETF issuer with broad US equity and thematic product suite.",
        "sources": [("Invesco", "https://www.invesco.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "ProShares",
        "website": "https://www.proshares.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity", "Options"],
        "firm_types": ["Vendor"],
        "summary": "ETF sponsor focused on leveraged and thematic equity strategies.",
        "sources": [("ProShares", "https://www.proshares.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Direxion",
        "website": "https://www.direxion.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "ETF provider known for leveraged and inverse equity products.",
        "sources": [("Direxion", "https://www.direxion.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Global X ETFs",
        "website": "https://www.globalxetfs.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "Thematic ETF issuer with US-listed equity and sector products.",
        "sources": [("Global X", "https://www.globalxetfs.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Roundhill Investments",
        "website": "https://www.roundhillinvestments.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity", "Options"],
        "firm_types": ["Vendor"],
        "summary": "Thematic ETF sponsor with options-income and sector equity products.",
        "sources": [("Roundhill", "https://www.roundhillinvestments.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Defiance ETFs",
        "website": "https://www.defianceetfs.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "Thematic and disruptive-technology ETF issuer.",
        "sources": [("Defiance ETFs", "https://www.defianceetfs.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "GraniteShares",
        "website": "https://graniteshares.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "ETF issuer focused on leveraged and thematic equity products.",
        "sources": [("GraniteShares", "https://graniteshares.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Innovator ETFs",
        "website": "https://www.innovatoretfs.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity", "Options"],
        "firm_types": ["Vendor"],
        "summary": "Defined-outcome and buffer ETF issuer.",
        "sources": [("Innovator ETFs", "https://www.innovatoretfs.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Pacer ETFs",
        "website": "https://www.paceretfs.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "Rules-based and trend-following ETF issuer.",
        "sources": [("Pacer ETFs", "https://www.paceretfs.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Simplify Asset Management",
        "website": "https://www.simplify.us",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity", "Options"],
        "firm_types": ["Vendor"],
        "summary": "ETF issuer focused on options-income and multi-asset strategies.",
        "sources": [("Simplify", "https://www.simplify.us")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Themes ETF Trust",
        "website": "https://themesetfs.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "Thematic ETF issuer targeting sector and macro themes.",
        "sources": [("Themes ETFs", "https://themesetfs.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Kurv Investment Management",
        "website": "https://www.kurvinvest.com",
        "country_region": "United States",
        "asset_buckets": ["ETF", "Equity"],
        "firm_types": ["Vendor"],
        "summary": "ETF issuer with yield and options-overlay product suite.",
        "sources": [("Kurv", "https://www.kurvinvest.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "ETF.com",
        "website": "https://www.etf.com",
        "country_region": "United States",
        "asset_buckets": ["ETF"],
        "firm_types": ["Vendor"],
        "summary": "ETF data and analytics platform serving issuers and advisors.",
        "sources": [("ETF.com", "https://www.etf.com")],
        "employee_count_estimated": True,
    },
    {
        "firm_name": "Cantor Fitzgerald",
        "website": "https://www.cantor.com",
        "country_region": "United States",
        "asset_buckets": ["Equity", "Options", "ETF"],
        "firm_types": ["Broker-Dealer", "Market Maker"],
        "summary": "Investment bank and broker-dealer with ETF primary and trading desks.",
        "sources": [("Cantor Fitzgerald", "https://www.cantor.com")],
        "employee_count_estimated": True,
    },
]


class ETFExchangeSource(BaseSource):
    name = "etf_exchange"

    def fetch_candidates(self) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        for entry in ETF_EXCHANGE_CURATED:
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
