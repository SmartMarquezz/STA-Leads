#!/usr/bin/env python3
"""Clean junk rows and migrate Daily Leads to the new column layout."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import NOTES_COLUMN_INDEX, OUTPUT_HEADERS, REACHED_OUT_COLUMN_INDEX, get_settings
from src.sources.serper_source import JUNK_TITLE_PATTERNS
from src.utils.http import is_plausible_firm_name
from src.utils.linkedin import resolve_linkedin_url
from src.sheets.client import SheetsClient

OLD_HEADER = [
    "Date",
    "Firm Name",
    "Firm Website",
    "Country / Region",
    "Asset Buckets",
    "Firm Type",
    "Firm Summary",
    "Rationale / Source",
    "Reached Out?",
    "Notes",
]


def _pad(row: list, size: int = 10) -> list:
    return row + [""] * (size - len(row))


JUNK_FIRM_NAMES = {
    "main management",
    "vestas wind systems",
    "broker-dealers etf list",
    "leading institutional market makers",
}


def _is_junk_firm(name: str) -> bool:
    if not name or not name.strip():
        return True
    if name.strip().lower() in JUNK_FIRM_NAMES:
        return True
    if not is_plausible_firm_name(name):
        return True
    return any(p.search(name) for p in JUNK_TITLE_PATTERNS)


def _migrate_old_row(row: list) -> list | None:
    row = _pad(row)
    firm_name = row[1].strip()
    if _is_junk_firm(firm_name):
        return None

    notes_parts = []
    if len(row) > 9 and row[9].strip():
        notes_parts.append(row[9].strip())
    # Drop auto score-signal noise from prior runs
    notes = " | ".join(n for n in notes_parts if not n.startswith("Score signals:"))

    return [
        firm_name,
        "",
        row[3].strip(),
        row[4].strip(),
        row[5].strip(),
        row[6].strip(),
        "",
        row[0].strip(),
        notes,
        row[7].strip(),
    ]


def _migrate_new_row(row: list, header: list) -> list | None:
    row = _pad(row)
    firm_name = row[0].strip()
    if _is_junk_firm(firm_name):
        return None
    linkedin = row[1].strip() if row[1].strip().startswith("http") else ""

    notes_col = header.index("Notes") if "Notes" in header else NOTES_COLUMN_INDEX
    date_col = header.index("Date") if "Date" in header else 7
    reached_col = header.index("Reached Out?") if "Reached Out?" in header else 6
    rationale_col = header.index("Rationale / Source") if "Rationale / Source" in header else 9

    return [
        firm_name,
        linkedin,
        row[2].strip(),
        row[3].strip(),
        row[4].strip(),
        row[5].strip(),
        row[reached_col].strip(),
        row[date_col].strip(),
        row[notes_col].strip(),
        row[rationale_col].strip(),
    ]


def main() -> int:
    settings = get_settings()
    client = SheetsClient(settings)
    sheet_name = settings.sta_leads_sheet_name
    sid = settings.sta_leads_spreadsheet_id

    raw = client.read_leads_rows(include_header=True)
    if not raw:
        rows_out = [OUTPUT_HEADERS]
    else:
        header = raw[0]
        is_old = header[:3] == OLD_HEADER[:3] if len(header) >= 3 else False
        rows_out = [OUTPUT_HEADERS]
        seen: set[str] = set()

        for row in raw[1:]:
            migrated = _migrate_old_row(row) if is_old else _migrate_new_row(row, header)
            if not migrated:
                continue
            key = migrated[0].lower()
            if key in seen:
                continue
            seen.add(key)
            rows_out.append(migrated)

    # Rewrite sheet: clear data rows then write all at once
    service = client.service.spreadsheets().values()
    service.clear(
        spreadsheetId=sid,
        range=f"'{sheet_name}'!A:J",
    ).execute()
    service.update(
        spreadsheetId=sid,
        range=f"'{sheet_name}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": rows_out},
    ).execute()
    client._format_reached_out_checkbox_column()

    kept = len(rows_out) - 1
    removed = max(0, len(raw) - 1 - kept) if raw else 0
    print(f"Sheet cleaned and migrated to new layout.")
    print(f"  Kept: {kept} lead rows")
    print(f"  Removed junk/duplicate: {removed}")
    print(f"  Columns: {', '.join(OUTPUT_HEADERS)}")
    print(f"  Reached Out? column ({REACHED_OUT_COLUMN_INDEX + 1}): empty checkboxes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
