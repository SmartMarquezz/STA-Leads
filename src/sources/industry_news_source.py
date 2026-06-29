"""Industry news, newsletters, and publication feeds for lead discovery."""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

import feedparser
from bs4 import BeautifulSoup

from src.sources.base import BaseSource
from src.sources.models import LeadCandidate
from src.sources.news_parsing import build_candidates_from_article

logger = logging.getLogger("sta_leads.sources.industry_news")

# Verified RSS/Atom feeds — includes newsletters visible in user inbox (JLN, Markets Media, etc.)
INDUSTRY_RSS_FEEDS: list[tuple[str, str]] = [
    ("John Lothian News", "https://www.johnlothiannews.com/feed/"),
    ("Markets Media", "https://www.marketsmedia.com/feed/"),
    ("ETF Trends", "https://www.etftrends.com/feed/"),
    ("ETF Strategy", "https://www.etfstrategy.com/feed/"),
    ("Nasdaq ETFs", "https://www.nasdaq.com/feed/rssoutbound?category=ETFs"),
    ("Traders Magazine", "https://www.tradersmagazine.com/feed/"),
    ("Finextra", "https://www.finextra.com/rss/headlines.aspx"),
    ("Global Custodian", "https://www.globalcustodian.com/feed/"),
    ("Global Trading", "https://www.globaltrading.net/feed/"),
    ("Finance Magnates", "https://www.financemagnates.com/feed/"),
    ("Waters Technology", "https://www.waterstechnology.com/feed"),
    ("The TRADE", "https://www.thetrader.com/feed/"),
    ("MarketWatch", "https://feeds.marketwatch.com/marketwatch/marketpulse/"),
    ("MarketWatch Top Stories", "https://feeds.marketwatch.com/marketwatch/topstories/"),
    ("PR Newswire Financial", "https://www.prnewswire.com/rss/financial-services-latest-news/financial-services-latest-news-list.rss"),
    ("Hedgeweek", "https://www.hedgeweek.com/feed/"),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("Blockworks", "https://blockworks.co/feed/"),
]

# Listing pages scraped for headlines when RSS is unavailable or as a supplement.
NEWS_LISTING_PAGES: list[tuple[str, str, str]] = [
    # name, url, domain match in href
    ("John Lothian News", "https://www.johnlothiannews.com/", "johnlothiannews.com"),
    ("Markets Media", "https://www.marketsmedia.com/", "marketsmedia.com"),
    ("ETF Trends", "https://www.etftrends.com/", "etftrends.com"),
    ("Global Trading", "https://www.globaltrading.net/", "globaltrading.net"),
    ("Waters Technology", "https://www.waterstechnology.com/", "waterstechnology.com"),
    ("The TRADE", "https://www.thetrader.com/", "thetrader.com"),
    ("ETF Strategy", "https://www.etfstrategy.com/", "etfstrategy.com"),
    ("Finextra", "https://www.finextra.com/latest-news", "finextra.com"),
]


class IndustryNewsSource(BaseSource):
    name = "industry_news"

    def fetch_candidates(self) -> list[LeadCandidate]:
        candidates: list[LeadCandidate] = []
        for feed_name, feed_url in INDUSTRY_RSS_FEEDS:
            try:
                batch = self._parse_rss_feed(feed_name, feed_url)
                candidates.extend(batch)
                logger.debug("RSS %s -> %d candidates", feed_name, len(batch))
            except Exception as exc:
                logger.warning("RSS feed failed %s: %s", feed_name, exc)

        for site_name, page_url, _ in NEWS_LISTING_PAGES:
            try:
                batch = self._scrape_listing_page(site_name, page_url)
                candidates.extend(batch)
                logger.debug("Scrape %s -> %d candidates", site_name, len(batch))
            except Exception as exc:
                logger.warning("Listing scrape failed %s: %s", site_name, exc)

        return candidates

    def _parse_rss_feed(self, feed_name: str, feed_url: str) -> list[LeadCandidate]:
        try:
            response = self.client.get(feed_url)
            if response.status_code >= 400:
                logger.warning("RSS HTTP %s for %s", response.status_code, feed_name)
                return []
            parsed = feedparser.parse(response.content)
        except Exception as exc:
            logger.warning("RSS fetch failed %s: %s", feed_name, exc)
            return []

        if parsed.bozo and not parsed.entries:
            logger.warning("RSS parse issue %s: %s", feed_name, parsed.bozo_exception)
            return []

        results: list[LeadCandidate] = []
        for entry in parsed.entries[:30]:
            title = (entry.get("title") or "").strip()
            link = (entry.get("link") or feed_url).strip()
            description = (entry.get("summary") or entry.get("description") or "").strip()
            description = re.sub(r"<[^>]+>", " ", description)
            results.extend(
                build_candidates_from_article(
                    feed_name=feed_name,
                    link=link,
                    title=title,
                    description=description,
                )
            )
        return results

    def _scrape_listing_page(self, site_name: str, page_url: str) -> list[LeadCandidate]:
        response = self.client.get(page_url)
        if response.status_code >= 400:
            return []

        soup = BeautifulSoup(response.text, "lxml")
        seen_titles: set[str] = set()
        results: list[LeadCandidate] = []

        for anchor in soup.find_all("a", href=True):
            href = anchor.get("href", "").strip()
            title = anchor.get_text(" ", strip=True)
            if not title or len(title) < 12 or len(title) > 140:
                continue
            if title.lower() in seen_titles:
                continue

            full_link = urljoin(page_url, href)
            domain_checks = {
                "John Lothian News": "johnlothiannews.com",
                "Markets Media": "marketsmedia.com",
                "ETF Trends": "etftrends.com",
                "Global Trading": "globaltrading.net",
                "Waters Technology": "waterstechnology.com",
                "The TRADE": "thetrader.com",
                "ETF Strategy": "etfstrategy.com",
                "Finextra": "finextra.com",
            }
            required_domain = domain_checks.get(site_name)
            if required_domain and required_domain not in full_link:
                continue
            # Skip nav/footer links
            if any(x in href.lower() for x in ("category", "tag", "author", "page/", "mailto:", "#")):
                continue
            if not re.search(r"/\d{4}/|/news/|/article", full_link):
                continue

            seen_titles.add(title.lower())
            results.extend(
                build_candidates_from_article(
                    feed_name=site_name,
                    link=full_link,
                    title=title,
                )
            )
            if len(seen_titles) >= 15:
                break

        return results
