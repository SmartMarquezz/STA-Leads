"""Queue and send daily LinkedIn connection requests."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from src.linkedin_agent.firm_extraction import extract_author_company
from src.linkedin_agent.leads_store import LeadsStore, normalize_firm_name
from src.linkedin_agent.models import ConnectionTarget

logger = logging.getLogger("sta_leads.linkedin_agent.connections")


def send_daily_connections(
    store: LeadsStore,
    *,
    feed_url: str,
    browser_state_path: Path,
    daily_limit: int = 25,
    feed_snapshot_path: Path | None = None,
    dry_run: bool = False,
) -> tuple[int, int, list[str]]:
    """
    Send up to `daily_limit` connection requests, prioritizing people at firms
    already in the leads store.
    """
    already_sent_today = store.connections_sent_today()
    remaining = max(0, daily_limit - already_sent_today)
    if remaining == 0:
        logger.info("Daily connection limit already reached (%d)", daily_limit)
        return 0, 0, []

    priority_firms = store.firm_names()
    targets = _discover_connection_targets(
        feed_url=feed_url,
        browser_state_path=browser_state_path,
        feed_snapshot_path=feed_snapshot_path,
        priority_firms=priority_firms,
        dry_run=dry_run,
    )

    sent = 0
    skipped = 0
    sent_firms: list[str] = []

    for target in targets:
        if sent >= remaining:
            break
        if store.has_sent_connection(target.profile_url):
            skipped += 1
            continue

        ok = _send_connection_request(
            target,
            browser_state_path=browser_state_path,
            dry_run=dry_run,
        )
        if ok:
            store.record_connection_sent(target.profile_url, target.person_name, target.firm_name)
            sent += 1
            if target.firm_name and target.firm_name not in sent_firms:
                sent_firms.append(target.firm_name)
            logger.info(
                "Connection sent: %s (%s @ %s)",
                target.person_name,
                target.profile_url,
                target.firm_name,
            )
        else:
            skipped += 1

    logger.info(
        "Connections: %d sent, %d skipped (limit %d/day, %d already sent today)",
        sent,
        skipped,
        daily_limit,
        already_sent_today,
    )
    return sent, skipped, sent_firms


def _discover_connection_targets(
    *,
    feed_url: str,
    browser_state_path: Path,
    feed_snapshot_path: Path | None,
    priority_firms: set[str],
    dry_run: bool,
) -> list[ConnectionTarget]:
    from src.linkedin_agent.feed_parser import _load_feed_html, parse_feed_html

    html = _load_feed_html(
        feed_url=feed_url,
        browser_state_path=browser_state_path,
        feed_snapshot_path=feed_snapshot_path,
        scroll_count=6,
        dry_run=dry_run,
    )
    if not html:
        return []

    posts = parse_feed_html(html)
    targets: list[ConnectionTarget] = []
    seen_urls: set[str] = set()

    for post in posts:
        profile_url = _extract_profile_url(post.post_url)
        if not profile_url or profile_url in seen_urls:
            continue
        seen_urls.add(profile_url)

        firm = post.author_company or extract_author_company(post.author_headline)
        firm_norm = normalize_firm_name(firm) if firm else ""
        priority = 10 if firm_norm and firm_norm in priority_firms else 1

        if post.author_name:
            targets.append(
                ConnectionTarget(
                    profile_url=profile_url,
                    person_name=post.author_name,
                    firm_name=firm,
                    headline=post.author_headline,
                    priority=priority,
                )
            )

    targets.sort(key=lambda t: t.priority, reverse=True)
    return targets


def _extract_profile_url(post_url: str) -> str:
    if "/in/" in post_url:
        match = re.search(r"(https?://[^/]+/in/[^/?#]+)", post_url)
        return match.group(1) if match else ""
    return ""


def _send_connection_request(
    target: ConnectionTarget,
    *,
    browser_state_path: Path,
    dry_run: bool,
) -> bool:
    if dry_run:
        logger.info("DRY RUN: would connect with %s (%s)", target.person_name, target.profile_url)
        return True

    if not target.profile_url:
        return False

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("Playwright required for connection automation")
        return False

    if not browser_state_path.exists():
        logger.error("Missing LinkedIn browser session at %s", browser_state_path)
        return False

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(browser_state_path))
        page = context.new_page()
        try:
            page.goto(target.profile_url, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_timeout(2000)

            connect_btn = page.locator(
                "button:has-text('Connect'), "
                "button[aria-label*='Connect'], "
                "div[aria-label*='Invite'][role='button']"
            ).first
            if connect_btn.count() == 0:
                # Try "More" menu
                more = page.locator("button[aria-label='More actions']").first
                if more.count():
                    more.click()
                    page.wait_for_timeout(500)
                    connect_btn = page.locator("div[aria-label*='Connect']").first

            if connect_btn.count() == 0:
                logger.debug("No Connect button for %s", target.profile_url)
                return False

            connect_btn.click()
            page.wait_for_timeout(800)

            send_btn = page.locator(
                "button:has-text('Send'), button[aria-label*='Send now']"
            ).first
            if send_btn.count():
                send_btn.click()
                page.wait_for_timeout(1000)
            return True
        except Exception as exc:
            logger.warning("Connection failed for %s: %s", target.profile_url, exc)
            return False
        finally:
            context.close()
            browser.close()
