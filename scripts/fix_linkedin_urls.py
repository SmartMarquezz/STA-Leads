#!/usr/bin/env python3
"""Re-verify and fix LinkedIn URLs on existing Daily Leads rows."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import get_settings
from src.sheets.client import SheetsClient
from src.sources.enrichment import CandidateEnricher
from src.sources.models import LeadCandidate
from src.utils.http import build_http_client
from src.utils.linkedin import resolve_linkedin_url

LINKEDIN_COL = 1


def main() -> int:
    settings = get_settings()
    client = SheetsClient(settings)
    rows = client.read_leads_rows(include_header=True)
    if len(rows) < 2:
        print("No data rows to fix.")
        return 0

    header, *data = rows
    http = build_http_client(settings)
    enricher = CandidateEnricher(settings)
    updated = 0

    try:
        for i, row in enumerate(data):
            row = row + [""] * (11 - len(row))
            firm_name = row[0].strip()
            if not firm_name:
                continue

            current = row[LINKEDIN_COL].strip()
            candidate = LeadCandidate(firm_name=firm_name, linkedin_url=current)
            if not candidate.website:
                candidate.website = enricher._guess_website(firm_name)

            website_html = ""
            if candidate.website:
                website_html = enricher._fetch_website_signals(candidate)

            resolved = resolve_linkedin_url(
                http,
                firm_name,
                website_html=website_html,
                existing_url=current,
            )

            if resolved != current:
                row[LINKEDIN_COL] = resolved
                data[i] = row
                updated += 1
                print(f"  {firm_name}")
                print(f"    was: {current or '(empty)'}")
                print(f"    now: {resolved or '(empty — no verified page found)'}")
            time.sleep(0.5)
    finally:
        enricher.close()
        http.close()

    if updated:
        out = [header] + data
        client.service.spreadsheets().values().update(
            spreadsheetId=settings.sta_leads_spreadsheet_id,
            range=f"'{settings.sta_leads_sheet_name}'!A1",
            valueInputOption="USER_ENTERED",
            body={"values": out},
        ).execute()

    print(f"Updated LinkedIn URLs on {updated} row(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
