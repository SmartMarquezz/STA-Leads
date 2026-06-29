#!/usr/bin/env python3
"""Validate local setup and print what's ready vs missing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import dotenv_values

SERVICE_ACCOUNT_EMAIL = "sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com"


def status(label: str, ok: bool, detail: str = "") -> None:
    mark = "OK" if ok else "MISSING"
    suffix = f" — {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")


def main() -> int:
    env = dotenv_values(ROOT / ".env")
    cred_path = ROOT / "credentials" / "service-account.json"
    venv_python = ROOT / ".venv" / "bin" / "python"

    status("Virtualenv", venv_python.exists(), str(venv_python) if venv_python.exists() else "run: python3 -m venv .venv && pip install -r requirements.txt")

    cred_ok = False
    cred_email = ""
    if cred_path.exists():
        try:
            data = json.loads(cred_path.read_text(encoding="utf-8"))
            cred_email = data.get("client_email", "")
            cred_ok = data.get("type") == "service_account" and bool(data.get("private_key"))
        except json.JSONDecodeError:
            pass
    status("Service account JSON", cred_ok, cred_email or f"expected {SERVICE_ACCOUNT_EMAIL}")

    clients_id = (env.get("STA_CLIENTS_SPREADSHEET_ID") or "").strip()
    leads_id = (env.get("STA_LEADS_SPREADSHEET_ID") or "").strip()
    sponsors_id = (env.get("STA_SPONSORS_SPREADSHEET_ID") or "").strip()
    smtp_user = (env.get("SMTP_USER") or "").strip()
    smtp_pass = (env.get("SMTP_PASSWORD") or env.get("GMAIL_APP_PASSWORD") or "").strip()
    status("STA clients spreadsheet ID", bool(clients_id), clients_id or "set STA_CLIENTS_SPREADSHEET_ID in .env")
    status("STA Leads spreadsheet ID", bool(leads_id), leads_id or "run bootstrap_google.py to create")
    status("STA Sponsors spreadsheet ID", bool(sponsors_id), sponsors_id or "set STA_SPONSORS_SPREADSHEET_ID in .env")
    status("Email SMTP credentials", bool(smtp_user and smtp_pass), "set SMTP_USER + SMTP_PASSWORD (Gmail app password)")

    if cred_ok and clients_id and leads_id:
        try:
            from src.sheets.client import SheetsClient
            from src.config.settings import Settings

            settings = Settings.from_env()
            result = SheetsClient(settings).test_connection()
            status("Google Sheets connection", result["clients_sheet_found"] and result["leads_sheet_found"], json.dumps(result))
            if not result["clients_sheet_found"]:
                print(f"Share clients sheet with: {SERVICE_ACCOUNT_EMAIL}")
                return 1
            return 0
        except Exception as exc:
            status("Google Sheets connection", False, str(exc))
            print(f"Share both sheets with: {SERVICE_ACCOUNT_EMAIL}")
            return 1

    print()
    print("Setup steps:")
    print("  1. Download service account JSON key and run: python scripts/find_service_account_key.py")
    print("  2. Set STA_CLIENTS_SPREADSHEET_ID in .env (existing clients sheet)")
    print(f"  3. Share both sheets with Editor access to: {SERVICE_ACCOUNT_EMAIL}")
    print("  4. Run: python scripts/bootstrap_google.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
