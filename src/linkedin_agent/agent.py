"""
Jim Kwiatkowski LinkedIn Agent
==============================

Daily workflow:
1. Scrape Jim's LinkedIn feed → extract firm names → tag source = "LinkedIn"
2. For each STA sponsor → AI/static competitor lookup → tag source = "Competitor – <Sponsor>"
3. Upsert into SQLite leads store (dedupe by firm_name, merge sources/context)
4. Export data/leads.csv for Google Sheets upload
5. Send ~25 connection requests/day, prioritizing people at firms in the leads list

Source tagging
--------------
- **LinkedIn**: firm appeared in Jim's feed (author company, @mention, company page link)
- **Competitor – FlexTrade**: returned by competitor lookup for sponsor "FlexTrade"
  Multiple sources are merged with "; " on one row (e.g. "LinkedIn; Competitor – Webull")

Competitor discovery
--------------------
Pluggable via LINKEDIN_COMPETITOR_LOOKUP:
- `composite` (default): curated static map + Serper web search (SERPER_API_KEY)
- `static`: offline curated map only
- `serper`: Serper-only

Swap the lookup by implementing CompetitorLookup in competitors.py.
"""

from __future__ import annotations

import logging

from src.linkedin_agent.competitors import build_competitor_lookup, find_competitors_for_sponsors
from src.linkedin_agent.config import LinkedInAgentSettings, get_linkedin_settings
from src.linkedin_agent.connections import send_daily_connections
from src.linkedin_agent.feed_parser import fetch_feed_and_extract_leads
from src.linkedin_agent.leads_store import LeadsStore, export_leads_to_csv, update_leads_store
from src.linkedin_agent.models import AgentRunStats, LeadInput
from src.linkedin_agent.sponsor_config import load_sponsor_firms
from src.utils.logging import setup_logging

logger = logging.getLogger("sta_leads.linkedin_agent")


def run_daily_agent(settings: LinkedInAgentSettings | None = None) -> AgentRunStats:
    settings = settings or get_linkedin_settings()
    setup_logging(settings.log_level)
    stats = AgentRunStats()

    store = LeadsStore(settings.leads_db_path)
    sponsors = load_sponsor_firms(
        csv_path=settings.sponsors_csv_path,
        json_path=settings.sponsors_json_path,
        use_google_sheets=settings.use_google_sponsors,
    )

    # A — LinkedIn feed
    linkedin_leads, _posts = fetch_feed_and_extract_leads(
        feed_url=settings.feed_url,
        browser_state_path=settings.browser_state_path,
        feed_snapshot_path=settings.feed_snapshot_path,
        scroll_count=settings.feed_scroll_count,
        known_sponsors=sponsors,
        dry_run=settings.dry_run,
    )
    li_added, li_updated = update_leads_store(store, linkedin_leads)
    stats.linkedin_firms_added = li_added
    stats.leads_updated += li_updated

    # B — Competitor discovery
    lookup = build_competitor_lookup(settings.competitor_lookup, settings.serper_api_key)
    try:
        competitor_leads = find_competitors_for_sponsors(
            sponsors,
            lookup,
            existing_firm_norms=store.firm_names(),
        )
    finally:
        if hasattr(lookup, "close"):
            lookup.close()

    comp_added, comp_updated = update_leads_store(store, competitor_leads)
    stats.competitor_firms_added = comp_added
    stats.leads_updated += comp_updated

    # C — Export CSV
    export_leads_to_csv(store, settings.leads_csv_path)

    # D — Connections
    sent, skipped, firms = send_daily_connections(
        store,
        feed_url=settings.feed_url,
        browser_state_path=settings.browser_state_path,
        daily_limit=settings.daily_connection_limit,
        feed_snapshot_path=settings.feed_snapshot_path,
        dry_run=settings.dry_run,
    )
    stats.connections_sent = sent
    stats.connections_skipped = skipped
    stats.connection_targets = firms

    logger.info(
        "LinkedIn agent finished — LinkedIn +%d, Competitors +%d, updated %d, "
        "connections %d sent to firms: %s",
        stats.linkedin_firms_added,
        stats.competitor_firms_added,
        stats.leads_updated,
        stats.connections_sent,
        ", ".join(stats.connection_targets[:10]) or "(none)",
    )
    return stats
