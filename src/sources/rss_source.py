"""RSS feed source ingestion for industry news and publications."""

from __future__ import annotations

import logging
import re

import feedparser

from src.sources.base import (
    BaseSource,
    classify_asset_buckets,
    classify_firm_types,
    clean_firm_name,
    infer_country_region,
)
from src.sources.models import LeadCandidate
from src.utils.http import FIRM_SUFFIX_PATTERN, is_plausible_firm_name

logger = logging.getLogger("sta_leads.sources.rss")

RSS_FEEDS = [
    ("Traders Magazine", "https://www.tradersmagazine.com/feed/"),
    ("ETF Trends", "https://www.etftrends.com/feed/"),
    ("MarketWatch ETFs", "https://feeds.marketwatch.com/marketwatch/marketpulse/"),
]


class RSSSource(BaseSource):
    name = "rss_feeds"

    def fetch_candidates(self) -> list[LeadCandidate]:
        candidates: list[LeadCandidate] = []
        for feed_name, feed_url in RSS_FEEDS:
            try:
                parsed = feedparser.parse(feed_url)
                if parsed.bozo and not parsed.entries:
                    logger.warning("RSS feed failed %s: %s", feed_name, parsed.bozo_exception)
                    continue
                candidates.extend(self._parse_feed(feed_name, feed_url, parsed.entries))
            except Exception as exc:
                logger.warning("RSS feed failed %s: %s", feed_name, exc)
        return candidates

    def _parse_feed(self, feed_name: str, feed_url: str, entries: list) -> list[LeadCandidate]:
        results: list[LeadCandidate] = []
        for entry in entries[:25]:
            title = (entry.get("title") or "").strip()
            link = (entry.get("link") or feed_url).strip()
            description = (entry.get("summary") or entry.get("description") or "").strip()
            description = re.sub(r"<[^>]+>", " ", description)
            content = f"{title} {description}"

            asset_buckets = classify_asset_buckets(content)
            firm_types = classify_firm_types(content)
            if not asset_buckets or not firm_types:
                continue

            names: set[str] = set()
            for match in FIRM_SUFFIX_PATTERN.findall(content):
                names.add(clean_firm_name(match))

            for name in names:
                if not is_plausible_firm_name(name):
                    continue
                candidate = LeadCandidate(
                    firm_name=name,
                    country_region=infer_country_region(content),
                    asset_buckets=asset_buckets,
                    firm_types=firm_types,
                    summary=title[:200],
                    recent_visibility=True,
                )
                candidate.add_source(feed_name, link)
                results.append(candidate)
        return results
