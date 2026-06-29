"""Data models for the LinkedIn agent."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class LeadInput:
    firm_name: str
    source: str  # "LinkedIn" or "Competitor – <SponsorName>"
    context: str = ""
    url: str = ""
    category: str = ""


@dataclass
class LeadRecord:
    firm_name: str
    sources: list[str] = field(default_factory=list)
    context: str = ""
    url: str = ""
    category: str = ""
    first_seen_at: str = ""
    updated_at: str = ""

    @property
    def source_display(self) -> str:
        return "; ".join(self.sources)


@dataclass
class FeedPost:
    post_url: str
    author_name: str
    author_headline: str
    author_company: str
    text: str
    company_urls: list[str] = field(default_factory=list)
    mentioned_firms: list[str] = field(default_factory=list)


@dataclass
class ConnectionTarget:
    profile_url: str
    person_name: str
    firm_name: str
    headline: str = ""
    priority: int = 0


@dataclass
class AgentRunStats:
    linkedin_firms_added: int = 0
    competitor_firms_added: int = 0
    leads_updated: int = 0
    connections_sent: int = 0
    connections_skipped: int = 0
    connection_targets: list[str] = field(default_factory=list)
