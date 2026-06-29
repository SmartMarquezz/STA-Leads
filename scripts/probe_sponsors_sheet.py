#!/usr/bin/env python3
"""Verify access to STA's Sponsors spreadsheet (2026 sponsors tab)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import get_settings
from src.sheets.client import SheetsClient


def main() -> int:
    settings = get_settings()
    if not settings.sta_sponsors_spreadsheet_id:
        print("STA_SPONSORS_SPREADSHEET_ID is not set in .env")
        print()
        print("Add the spreadsheet ID from the URL:")
        print("  https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/edit")
        print()
        print(f"Share the sheet with Editor access: sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com")
        print(f"Set STA_SPONSORS_SHEET_NAME=2026 sponsors (or your tab name)")
        return 1

    client = SheetsClient(settings)
    tabs = client.get_sheet_titles(settings.sta_sponsors_spreadsheet_id)
    print(f"Sponsors spreadsheet tabs: {tabs}")

    names = client.read_sponsor_firm_names()
    if not names:
        print(f"WARNING: No sponsor names loaded from tab '{settings.sta_sponsors_sheet_name}'")
        print("Check tab name and that column A contains firm names.")
        return 1

    print(f"Loaded {len(names)} sponsor exclusion names.")
    print("Sample:", ", ".join(names[:8]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
