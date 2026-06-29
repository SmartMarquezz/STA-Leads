"""Source aggregator orchestrating all ingestion modules."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from src.config.settings import Settings
from src.sources.base import BaseSource, merge_candidates
from src.sources.etf_exchange_source import ETFExchangeSource
from src.sources.etf_issuer_directory_source import ETFIssuerDirectorySource
from src.sources.fix_community_source import FIXCommunitySource
from src.sources.models import LeadCandidate
from src.sources.regulatory_source import RegulatorySource
from src.sources.industry_news_source import IndustryNewsSource
from src.sources.serper_source import SerperSearchSource

logger = logging.getLogger("sta_leads.sources.aggregator")


@dataclass
class GatherStats:
    sources_queried: int = 0
    raw_candidates: int = 0
    merged_candidates: int = 0
    source_errors: list[str] = field(default_factory=list)


def get_all_sources(settings: Settings) -> list[BaseSource]:
    return [
        ETFIssuerDirectorySource(settings),
        ETFExchangeSource(settings),
        IndustryNewsSource(settings),
        FIXCommunitySource(settings),
        RegulatorySource(settings),
        SerperSearchSource(settings),
    ]


def gather_candidates(settings: Settings) -> tuple[list[LeadCandidate], GatherStats]:
    stats = GatherStats()
    all_candidates: list[LeadCandidate] = []
    sources = get_all_sources(settings)

    for source in sources:
        try:
            logger.info("Querying source: %s", source.name)
            batch = source.fetch_candidates()
            stats.sources_queried += 1
            stats.raw_candidates += len(batch)
            all_candidates.extend(batch)
            logger.info("Source %s returned %d candidates", source.name, len(batch))
        except Exception as exc:
            msg = f"{source.name}: {exc}"
            stats.source_errors.append(msg)
            logger.exception("Source failed: %s", source.name)
        finally:
            source.close()

    merged = merge_candidates(all_candidates)
    stats.merged_candidates = len(merged)
    return merged, stats
