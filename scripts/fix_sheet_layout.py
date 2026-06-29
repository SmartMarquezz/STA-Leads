#!/usr/bin/env python3
"""Fix header order and realign Daily Leads columns."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import OUTPUT_HEADERS, REACHED_OUT_COLUMN_INDEX, get_settings
from src.sheets.client import SheetsClient
from src.sheets.notes import build_notes_from_sheet_row

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_date(value: str) -> bool:
    return bool(DATE_RE.match((value or "").strip()))


def _is_rationale(value: str) -> bool:
    v = (value or "").strip()
    return v.startswith("Asset buckets:") or v.startswith("Firm type:")


def _normalize_row(row: list) -> list:
    row = row + [""] * (10 - len(row))

    firm_name = row[0].strip()
    linkedin = row[1].strip()
    country = row[2].strip()
    buckets = row[3].strip()
    types = row[4].strip()
    summary = row[5].strip()

    # Detect misaligned cells from prior header mismatch
    notes_parts: list[str] = []
    date = ""
    rationale = ""
    reached_out = ""

    for idx in (6, 7, 8, 9):
        cell = row[idx].strip()
        if not cell:
            continue
        if _is_date(cell):
            date = cell
        elif _is_rationale(cell):
            rationale = cell
        elif idx == 6 or "Net-new lead" in cell or "Related entity" in cell or "Related to:" in cell:
            notes_parts.append(cell)
        elif idx == 8 and not _is_date(cell) and not _is_rationale(cell):
            notes_parts.append(cell)

    if not notes_parts:
        notes = build_notes_from_sheet_row(
            firm_name=firm_name,
            summary=summary,
            rationale=rationale,
        )
    else:
        # Dedupe overlapping note fragments
        seen: set[str] = set()
        deduped: list[str] = []
        for part in notes_parts:
            key = part[:80]
            if key not in seen:
                seen.add(key)
                deduped.append(part)
        notes = " ".join(deduped)

    if not rationale and len(row) > 9:
        rationale = row[9].strip()
    if not date:
        for idx in (7, 8):
            if _is_date(row[idx]):
                date = row[idx].strip()
                break

    return [
        firm_name,
        linkedin,
        country,
        buckets,
        types,
        summary,
        reached_out,
        date,
        notes,
        rationale,
    ]


def main() -> int:
    settings = get_settings()
    client = SheetsClient(settings)
    raw = client.read_leads_rows(include_header=True)
    if not raw:
        print("Sheet is empty.")
        return 0

    fixed_rows = [_normalize_row(r) for r in raw[1:]]
    out = [OUTPUT_HEADERS] + fixed_rows

    client.service.spreadsheets().values().clear(
        spreadsheetId=settings.sta_leads_spreadsheet_id,
        range=f"'{settings.sta_leads_sheet_name}'!A:J",
    ).execute()
    client.service.spreadsheets().values().update(
        spreadsheetId=settings.sta_leads_spreadsheet_id,
        range=f"'{settings.sta_leads_sheet_name}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": out},
    ).execute()
    client._format_reached_out_checkbox_column()

    print("Fixed header row and realigned all data rows.")
    print(f"Columns: {' | '.join(OUTPUT_HEADERS)}")
    print(f"Reached Out? checkbox column: {REACHED_OUT_COLUMN_INDEX + 1} (G)")
    print(f"Rows updated: {len(fixed_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
