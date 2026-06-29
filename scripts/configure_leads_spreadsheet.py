#!/usr/bin/env python3
"""Configure the STA Leads output spreadsheet and create the Daily Leads tab."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import set_key
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ENV_PATH = ROOT / ".env"
LEADS_SPREADSHEET_ID = "1jf_jb1yXaBuA8m9bD07CT_9QTrfD9iDvlevMRWKYZvk"
LEADS_TAB = "Daily Leads"
SERVICE_ACCOUNT = "sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com"
from src.config.settings import OUTPUT_HEADERS


def _sheets():
    creds = service_account.Credentials.from_service_account_file(
        str(ROOT / "credentials" / "service-account.json"),
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _ensure_tab(service, spreadsheet_id: str, title: str) -> int:
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    print(f"Spreadsheet: {meta['properties']['title']}")
    for sheet in meta.get("sheets", []):
        if sheet["properties"]["title"] == title:
            return sheet["properties"]["sheetId"]
    resp = service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": [{"addSheet": {"properties": {"title": title}}}]},
    ).execute()
    return resp["replies"][0]["addSheet"]["properties"]["sheetId"]


def main() -> int:
    service = _sheets()
    try:
        leads_sheet_id = _ensure_tab(service, LEADS_SPREADSHEET_ID, LEADS_TAB)
    except HttpError as exc:
        if exc.status_code == 403:
            print("Permission denied — share this spreadsheet with Editor access:")
            print(f"  {SERVICE_ACCOUNT}")
            print()
            print(f"URL: https://docs.google.com/spreadsheets/d/{LEADS_SPREADSHEET_ID}/edit")
            return 1
        raise

    existing = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=LEADS_SPREADSHEET_ID, range=f"'{LEADS_TAB}'!A1:J1")
        .execute()
        .get("values", [])
    )
    if not existing:
        service.spreadsheets().values().update(
            spreadsheetId=LEADS_SPREADSHEET_ID,
            range=f"'{LEADS_TAB}'!A1:J1",
            valueInputOption="USER_ENTERED",
            body={"values": [OUTPUT_HEADERS]},
        ).execute()
        service.spreadsheets().batchUpdate(
            spreadsheetId=LEADS_SPREADSHEET_ID,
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
        print(f"Created '{LEADS_TAB}' headers")
    else:
        print(f"'{LEADS_TAB}' headers already exist")

    set_key(ENV_PATH, "STA_LEADS_SPREADSHEET_ID", LEADS_SPREADSHEET_ID)
    set_key(ENV_PATH, "STA_LEADS_SHEET_NAME", LEADS_TAB)
    print()
    print("Updated .env:")
    print(f"  STA_LEADS_SPREADSHEET_ID={LEADS_SPREADSHEET_ID}")
    print(f"  STA_LEADS_SHEET_NAME={LEADS_TAB}")
    print(f"URL: https://docs.google.com/spreadsheets/d/{LEADS_SPREADSHEET_ID}/edit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
