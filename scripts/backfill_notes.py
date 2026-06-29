#!/usr/bin/env python3
"""Backfill empty Notes column on existing Daily Leads rows."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import NOTES_COLUMN_INDEX, get_settings
from src.sheets.client import SheetsClient
from src.sheets.notes import build_notes_from_sheet_row


def main() -> int:
    settings = get_settings()
    client = SheetsClient(settings)
    rows = client.read_leads_rows(include_header=True)
    if len(rows) < 2:
        print("No data rows to backfill.")
        return 0

    header, *data = rows
    updated = 0
    for i, row in enumerate(data):
        row = row + [""] * (10 - len(row))
        if row[NOTES_COLUMN_INDEX].strip():
            data[i] = row
            continue
        row[NOTES_COLUMN_INDEX] = build_notes_from_sheet_row(
            firm_name=row[0],
            summary=row[5],
            rationale=row[9],
            existing_notes=row[NOTES_COLUMN_INDEX],
        )
        data[i] = row
        updated += 1

    out = [header] + data
    client.service.spreadsheets().values().update(
        spreadsheetId=settings.sta_leads_spreadsheet_id,
        range=f"'{settings.sta_leads_sheet_name}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": out},
    ).execute()

    print(f"Backfilled Notes on {updated} rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
