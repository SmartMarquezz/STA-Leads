#!/usr/bin/env python3
"""Bootstrap Google Sheets: install credentials, create output sheet, verify access."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import dotenv_values, set_key

ENV_PATH = ROOT / ".env"
SERVICE_ACCOUNT_EMAIL = "sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com"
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


def _load_env() -> dict[str, str]:
    return {k: v for k, v in dotenv_values(ENV_PATH).items() if v is not None}


def _set_env(key: str, value: str) -> None:
    set_key(ENV_PATH, key, value)


def _ensure_credentials() -> Path:
    from scripts.find_service_account_key import main as install_key

    cred_path = ROOT / "credentials" / "service-account.json"
    if not cred_path.exists():
        code = install_key()
        if code != 0:
            raise SystemExit(code)
    return cred_path


def _build_sheets_service(cred_path: Path):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(cred_path),
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _create_leads_spreadsheet(service) -> str:
    body = {
        "properties": {"title": "STA Leads"},
        "sheets": [{"properties": {"title": "Daily Leads"}}],
    }
    created = service.spreadsheets().create(body=body).execute()
    spreadsheet_id = created["spreadsheetId"]

    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range="'Daily Leads'!A1:J1",
        valueInputOption="USER_ENTERED",
        body={"values": [OUTPUT_HEADERS]},
    ).execute()

    sheet_id = created["sheets"][0]["properties"]["sheetId"]
    service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "requests": [
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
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

    return spreadsheet_id


def _verify_clients_sheet(service, spreadsheet_id: str, sheet_name: str) -> int:
    values = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=spreadsheet_id, range=f"'{sheet_name}'!A:A")
        .execute()
        .get("values", [])
    )
    return len([row[0] for row in values if row and row[0].strip()])


def main() -> int:
    if not ENV_PATH.exists():
        print(f"Missing {ENV_PATH}. Copy from .env.example first.")
        return 1

    cred_path = _ensure_credentials()
    data = json.loads(cred_path.read_text(encoding="utf-8"))
    email = data.get("client_email", "")
    print(f"Using service account: {email}")

    service = _build_sheets_service(cred_path)
    env = _load_env()

    leads_id = env.get("STA_LEADS_SPREADSHEET_ID", "").strip()
    if not leads_id:
        print("Creating output spreadsheet: STA Leads")
        leads_id = _create_leads_spreadsheet(service)
        _set_env("STA_LEADS_SPREADSHEET_ID", leads_id)
        print(f"Created STA Leads spreadsheet: {leads_id}")
        print(f"URL: https://docs.google.com/spreadsheets/d/{leads_id}/edit")
    else:
        print(f"Using existing STA Leads spreadsheet: {leads_id}")

    clients_id = env.get("STA_CLIENTS_SPREADSHEET_ID", "").strip()
    clients_sheet = env.get("STA_CLIENTS_SHEET_NAME", "Sheet1").strip() or "Sheet1"

    if not clients_id:
        print()
        print("ACTION REQUIRED: set STA clients exclusion spreadsheet ID.")
        print("Paste the URL or ID of your existing STA clients Google Sheet into .env:")
        print("  STA_CLIENTS_SPREADSHEET_ID=<id-from-url>")
        print()
        print(f"Then share that sheet with Editor access to:")
        print(f"  {SERVICE_ACCOUNT_EMAIL}")
        print()
        print("After updating .env, rerun:")
        print("  python scripts/bootstrap_google.py")
        return 1

    try:
        count = _verify_clients_sheet(service, clients_id, clients_sheet)
        print(f"Clients exclusion sheet OK: {count} names in column A of '{clients_sheet}'")
    except Exception as exc:
        print()
        print("Could not read STA clients sheet.")
        print(f"Error: {exc}")
        print()
        print("Share the clients spreadsheet with Editor access to:")
        print(f"  {SERVICE_ACCOUNT_EMAIL}")
        print()
        print("Spreadsheet ID configured:", clients_id)
        return 1

    _set_env("GOOGLE_APPLICATION_CREDENTIALS", "./credentials/service-account.json")
    print()
    print("Bootstrap complete.")
    print("Next:")
    print("  python scripts/test_sheets_connection.py")
    print("  python scripts/run_dry_run.py")
    print("  python scripts/run_daily.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
