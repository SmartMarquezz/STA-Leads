#!/usr/bin/env python3
"""Import STA clients CSV and create Daily Leads tab on shared spreadsheet."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import dotenv_values, set_key
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ENV_PATH = ROOT / ".env"
CLIENTS_CSV = Path.home() / "Downloads" / "STA's Clients - Sheet1.csv"
SHARED_SPREADSHEET_ID = "1TNtBphrr82md8ykawl7X24Wxd6J_4oCq59M6Wkif0VI"
CLIENTS_TAB = "STA Clients"
LEADS_TAB = "Daily Leads"
OUTPUT_HEADERS = [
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


def _sheets():
    creds = service_account.Credentials.from_service_account_file(
        str(ROOT / "credentials" / "service-account.json"),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _ensure_tab(service, spreadsheet_id: str, title: str) -> int:
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    for sheet in meta.get("sheets", []):
        if sheet["properties"]["title"] == title:
            return sheet["properties"]["sheetId"]
    resp = service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [{"addSheet": {"properties": {"title": title}}}]},
    ).execute()
    return resp["replies"][0]["addSheet"]["properties"]["sheetId"]


def _load_client_names() -> list[list[str]]:
    if not CLIENTS_CSV.exists():
        raise FileNotFoundError(f"Clients CSV not found: {CLIENTS_CSV}")
    names: list[list[str]] = [["Company"]]
    seen: set[str] = set()
    with CLIENTS_CSV.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            company = (row.get("Company") or "").strip()
            if company and company.lower() not in seen:
                seen.add(company.lower())
                names.append([company])
    return names


def main() -> int:
    service = _sheets()

    clients_sheet_id = _ensure_tab(service, SHARED_SPREADSHEET_ID, CLIENTS_TAB)
    leads_sheet_id = _ensure_tab(service, SHARED_SPREADSHEET_ID, LEADS_TAB)

    client_rows = _load_client_names()
    service.spreadsheets().values().clear(
        spreadsheetId=SHARED_SPREADSHEET_ID,
        range=f"'{CLIENTS_TAB}'!A:Z",
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=SHARED_SPREADSHEET_ID,
        range=f"'{CLIENTS_TAB}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": client_rows},
    ).execute()
    print(f"Uploaded {len(client_rows) - 1} client firm names to tab '{CLIENTS_TAB}'")

    existing = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=SHARED_SPREADSHEET_ID, range=f"'{LEADS_TAB}'!A1:J1")
        .execute()
        .get("values", [])
    )
    if not existing:
        service.spreadsheets().values().update(
            spreadsheetId=SHARED_SPREADSHEET_ID,
            range=f"'{LEADS_TAB}'!A1:J1",
            valueInputOption="USER_ENTERED",
            body={"values": [OUTPUT_HEADERS]},
        ).execute()
        service.spreadsheets().batchUpdate(
            spreadsheetId=SHARED_SPREADSHEET_ID,
            body={
                "requests": [
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": leads_sheet_id,
                                "startRowIndex": 1,
                                "startColumnIndex": 8,
                                "endColumnIndex": 9,
                            },
                            "cell": {"dataValidation": {"condition": {"type": "BOOLEAN"}}},
                            "fields": "dataValidation",
                        }
                    }
                ]
            },
        ).execute()
        print(f"Created headers on tab '{LEADS_TAB}'")
    else:
        print(f"Headers already present on tab '{LEADS_TAB}'")

    set_key(ENV_PATH, "STA_CLIENTS_SPREADSHEET_ID", SHARED_SPREADSHEET_ID)
    set_key(ENV_PATH, "STA_CLIENTS_SHEET_NAME", CLIENTS_TAB)
    set_key(ENV_PATH, "STA_LEADS_SPREADSHEET_ID", SHARED_SPREADSHEET_ID)
    set_key(ENV_PATH, "STA_LEADS_SHEET_NAME", LEADS_TAB)
    set_key(ENV_PATH, "GOOGLE_APPLICATION_CREDENTIALS", "./credentials/service-account.json")

    print()
    print("Configured .env:")
    print(f"  STA_CLIENTS_SPREADSHEET_ID={SHARED_SPREADSHEET_ID}")
    print(f"  STA_CLIENTS_SHEET_NAME={CLIENTS_TAB}")
    print(f"  STA_LEADS_SPREADSHEET_ID={SHARED_SPREADSHEET_ID}")
    print(f"  STA_LEADS_SHEET_NAME={LEADS_TAB}")
    print()
    print(f"Sheet URL: https://docs.google.com/spreadsheets/d/{SHARED_SPREADSHEET_ID}/edit")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except HttpError as exc:
        print(f"Google API error: {exc}")
        raise SystemExit(1)
