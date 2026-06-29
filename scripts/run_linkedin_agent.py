#!/usr/bin/env python3
"""
Daily Jim Kwiatkowski LinkedIn agent.

  python scripts/run_linkedin_agent.py              # full run
  python scripts/run_linkedin_agent.py --competitors-only
  python scripts/run_linkedin_agent.py --export-only
  LINKEDIN_DRY_RUN=true python scripts/run_linkedin_agent.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.linkedin_agent.agent import run_daily_agent
from src.linkedin_agent.competitors import build_competitor_lookup, find_competitors_for_sponsors
from src.linkedin_agent.config import get_linkedin_settings
from src.linkedin_agent.feed_parser import fetch_feed_and_extract_leads
from src.linkedin_agent.leads_store import LeadsStore, export_leads_to_csv, update_leads_store
from src.linkedin_agent.sponsor_config import load_sponsor_firms
from src.utils.logging import setup_logging


def main() -> int:
    parser = argparse.ArgumentParser(description="STA LinkedIn outreach agent")
    parser.add_argument("--competitors-only", action="store_true", help="Skip feed scrape; refresh competitors")
    parser.add_argument("--export-only", action="store_true", help="Export leads.csv from DB only")
    parser.add_argument("--feed-only", action="store_true", help="Scrape feed and update store only")
    args = parser.parse_args()

    settings = get_linkedin_settings()
    setup_logging(settings.log_level)
    store = LeadsStore(settings.leads_db_path)

    if args.export_only:
        count = export_leads_to_csv(store, settings.leads_csv_path)
        print(f"Exported {count} leads to {settings.leads_csv_path}")
        return 0

    sponsors = load_sponsor_firms(
        csv_path=settings.sponsors_csv_path,
        json_path=settings.sponsors_json_path,
        use_google_sheets=settings.use_google_sponsors,
    )

    if args.competitors_only:
        lookup = build_competitor_lookup(settings.competitor_lookup, settings.serper_api_key)
        try:
            leads = find_competitors_for_sponsors(sponsors, lookup, existing_firm_norms=store.firm_names())
        finally:
            if hasattr(lookup, "close"):
                lookup.close()
        added, updated = update_leads_store(store, leads)
        export_leads_to_csv(store, settings.leads_csv_path)
        print(f"Competitors: {added} new, {updated} updated")
        return 0

    if args.feed_only:
        leads, _ = fetch_feed_and_extract_leads(
            feed_url=settings.feed_url,
            browser_state_path=settings.browser_state_path,
            feed_snapshot_path=settings.feed_snapshot_path,
            scroll_count=settings.feed_scroll_count,
            known_sponsors=sponsors,
            dry_run=settings.dry_run,
        )
        added, updated = update_leads_store(store, leads)
        export_leads_to_csv(store, settings.leads_csv_path)
        print(f"Feed: {added} new, {updated} updated")
        return 0

    stats = run_daily_agent(settings)
    print(
        f"Done — LinkedIn +{stats.linkedin_firms_added}, "
        f"Competitors +{stats.competitor_firms_added}, "
        f"connections {stats.connections_sent}, "
        f"CSV: {settings.leads_csv_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
