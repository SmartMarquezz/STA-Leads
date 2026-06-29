"""Scrape Jim Kwiatkowski's LinkedIn feed and extract lead firms."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from bs4 import BeautifulSoup

from src.linkedin_agent.firm_extraction import (
    extract_author_company,
    extract_firms_from_post_text,
    linkedin_company_url,
)
from src.linkedin_agent.models import FeedPost, LeadInput

logger = logging.getLogger("sta_leads.linkedin_agent.feed")

LINKEDIN_SOURCE = "LinkedIn"


def fetch_feed_and_extract_leads(
    *,
    feed_url: str,
    browser_state_path: Path,
    feed_snapshot_path: Path | None = None,
    scroll_count: int = 8,
    known_sponsors: list[str] | None = None,
    dry_run: bool = False,
) -> tuple[list[LeadInput], list[FeedPost]]:
    """
    Scroll Jim's LinkedIn home feed and extract firm leads.

    Uses Playwright with a saved browser session (linkedin_state.json).
    For offline/dev testing, set LINKEDIN_FEED_SNAPSHOT_PATH to an HTML file.
    """
    html = _load_feed_html(
        feed_url=feed_url,
        browser_state_path=browser_state_path,
        feed_snapshot_path=feed_snapshot_path,
        scroll_count=scroll_count,
        dry_run=dry_run,
    )
    if not html:
        logger.warning("No feed HTML retrieved — skipping LinkedIn extraction")
        return [], []

    posts = _parse_feed_html(html)
    logger.info("Parsed %d feed posts", len(posts))

    leads: list[LeadInput] = []
    seen_firms: set[str] = set()

    for post in posts:
        post_leads = _leads_from_post(post, known_sponsors=known_sponsors)
        for lead in post_leads:
            key = lead.firm_name.lower()
            if key in seen_firms:
                continue
            seen_firms.add(key)
            leads.append(lead)

    logger.info("Extracted %d unique firm leads from LinkedIn feed", len(leads))
    return leads, posts


def _load_feed_html(
    *,
    feed_url: str,
    browser_state_path: Path,
    feed_snapshot_path: Path | None,
    scroll_count: int,
    dry_run: bool,
) -> str:
    if feed_snapshot_path and feed_snapshot_path.exists():
        logger.info("Using feed snapshot: %s", feed_snapshot_path)
        return feed_snapshot_path.read_text(encoding="utf-8", errors="ignore")

    if dry_run:
        logger.info("DRY RUN: skipping live LinkedIn browser fetch")
        return ""

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error(
            "Playwright not installed. Run: pip install playwright && playwright install chromium"
        )
        return ""

    if not browser_state_path.exists():
        logger.error(
            "LinkedIn session not found at %s — log in once via scripts/linkedin_login.py",
            browser_state_path,
        )
        return ""

    html = ""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(browser_state_path))
        page = context.new_page()
        try:
            page.goto(feed_url, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(3000)
            for _ in range(scroll_count):
                page.mouse.wheel(0, 2500)
                page.wait_for_timeout(1500)
            html = page.content()
        except Exception as exc:
            logger.exception("LinkedIn feed fetch failed: %s", exc)
        finally:
            context.close()
            browser.close()
    return html


def parse_feed_html(html: str) -> list[FeedPost]:
    return _parse_feed_html(html)


def _parse_feed_html(html: str) -> list[FeedPost]:
    soup = BeautifulSoup(html, "lxml")
    posts: list[FeedPost] = []

    # LinkedIn DOM changes often — try multiple selectors.
    containers = soup.select(
        "div.feed-shared-update-v2, "
        "article[data-urn*='activity'], "
        "div[data-urn*='activity']"
    )
    if not containers:
        containers = soup.find_all("div", class_=re.compile(r"feed-shared", re.I))

    for node in containers[:60]:
        text = node.get_text("\n", strip=True)
        if len(text) < 40:
            continue

        author_name = _first_text(node, [".update-components-actor__name", ".feed-shared-actor__name"])
        headline = _first_text(node, [".update-components-actor__description", ".feed-shared-actor__description"])
        post_url = _first_href(node, "a[href*='/feed/update/'], a[href*='activity']") or ""

        company_urls = re.findall(
            r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[a-zA-Z0-9\-_%/]+",
            str(node),
            re.I,
        )
        mentioned = [f for f, _ in extract_firms_from_post_text(text)]

        posts.append(
            FeedPost(
                post_url=post_url,
                author_name=author_name,
                author_headline=headline,
                author_company=extract_author_company(headline),
                text=text[:4000],
                company_urls=company_urls,
                mentioned_firms=mentioned,
            )
        )
    return posts


def _leads_from_post(post: FeedPost, *, known_sponsors: list[str] | None) -> list[LeadInput]:
    leads: list[LeadInput] = []
    context_note = _context_note(post)

    if post.author_company:
        leads.append(
            LeadInput(
                firm_name=post.author_company,
                source=LINKEDIN_SOURCE,
                context=f"{context_note} (author company)",
                url=post.post_url,
                category="capital markets",
            )
        )

    for firm_name, category in extract_firms_from_post_text(post.text, known_sponsors=known_sponsors):
        leads.append(
            LeadInput(
                firm_name=firm_name,
                source=LINKEDIN_SOURCE,
                context=context_note,
                url=post.post_url,
                category=category,
            )
        )

    for company_url in post.company_urls:
        slug_match = re.search(r"/company/([^/?#]+)", company_url, re.I)
        if not slug_match:
            continue
        from src.linkedin_agent.firm_extraction import slug_to_firm_name

        firm_name = slug_to_firm_name(slug_match.group(1))
        leads.append(
            LeadInput(
                firm_name=firm_name,
                source=LINKEDIN_SOURCE,
                context=f"{context_note} (company page link)",
                url=linkedin_company_url(slug_match.group(1)),
                category="capital markets",
            )
        )
    return leads


def _context_note(post: FeedPost) -> str:
    if post.author_name:
        return f"Jim feed — post by {post.author_name}"
    return "Jim Kwiatkowski LinkedIn feed"


def _first_text(node, selectors: list[str]) -> str:
    for sel in selectors:
        el = node.select_one(sel)
        if el:
            text = el.get_text(" ", strip=True)
            if text:
                return text
    return ""


def _first_href(node, selector: str) -> str | None:
    el = node.select_one(selector)
    if el and el.get("href"):
        return el["href"]
    return None
