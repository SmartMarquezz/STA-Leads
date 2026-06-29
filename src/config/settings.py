"""Application configuration loaded from environment variables."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = PROJECT_ROOT / "logs"
CREDENTIALS_DIR = PROJECT_ROOT / "credentials"

ASSET_BUCKETS = ("Equity", "Options", "ETF")
FIRM_TYPES = ("Exchange", "Market Maker", "Retail", "Vendor", "Broker-Dealer")

OUTPUT_HEADERS = [
    "Firm Name",
    "LinkedIn",
    "Country / Region",
    "Asset Buckets",
    "Firm Type",
    "Firm Summary",
    "Reached Out?",
    "Date",
    "Notes",
    "Rationale / Source",
    "Lead Status",
]

# 0-based column indices
REACHED_OUT_COLUMN_INDEX = 6
NOTES_COLUMN_INDEX = 8
LEAD_STATUS_COLUMN_INDEX = 10
FIRM_NAME_COLUMN_INDEX = 0


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    google_credentials_path: str | None
    google_service_account_json: str | None
    sta_clients_spreadsheet_id: str
    sta_clients_sheet_name: str
    sta_leads_spreadsheet_id: str
    sta_leads_sheet_name: str
    sta_sponsors_spreadsheet_id: str | None
    sta_sponsors_sheet_name: str
    max_daily_leads: int
    min_etf_leads: int
    min_employee_count: int
    timezone: str
    dry_run: bool
    log_level: str
    fuzzy_match_threshold: int
    serper_api_key: str | None
    serper_max_queries: int
    serper_num_results: int
    notify_email_enabled: bool
    notify_email_from: str | None
    notify_email_recipients: tuple[str, ...]
    smtp_host: str
    smtp_port: int
    smtp_user: str | None
    smtp_password: str | None
    http_timeout_seconds: int
    http_user_agent: str

    @classmethod
    def from_env(cls) -> Settings:
        clients_id = os.getenv("STA_CLIENTS_SPREADSHEET_ID", "").strip()
        leads_id = os.getenv("STA_LEADS_SPREADSHEET_ID", "").strip()
        if not clients_id:
            raise ValueError("STA_CLIENTS_SPREADSHEET_ID is required")
        if not leads_id:
            raise ValueError("STA_LEADS_SPREADSHEET_ID is required")

        cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip() or None
        cred_json = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip() or None
        if not cred_path and not cred_json:
            default_path = CREDENTIALS_DIR / "service-account.json"
            if default_path.exists():
                cred_path = str(default_path)

        if cred_json:
            try:
                json.loads(cred_json)
            except json.JSONDecodeError as exc:
                raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON") from exc

        sponsors_id = os.getenv("STA_SPONSORS_SPREADSHEET_ID", "").strip() or None

        return cls(
            google_credentials_path=cred_path,
            google_service_account_json=cred_json,
            sta_clients_spreadsheet_id=clients_id,
            sta_clients_sheet_name=os.getenv("STA_CLIENTS_SHEET_NAME", "Sheet1").strip(),
            sta_leads_spreadsheet_id=leads_id,
            sta_leads_sheet_name=os.getenv("STA_LEADS_SHEET_NAME", "Daily Leads").strip(),
            sta_sponsors_spreadsheet_id=sponsors_id,
            sta_sponsors_sheet_name=os.getenv("STA_SPONSORS_SHEET_NAME", "2026 sponsors").strip(),
            max_daily_leads=int(os.getenv("MAX_DAILY_LEADS", "10")),
            min_etf_leads=int(os.getenv("MIN_ETF_LEADS", "6")),
            min_employee_count=int(os.getenv("MIN_EMPLOYEE_COUNT", "50")),
            timezone=os.getenv("TIMEZONE", "America/New_York").strip(),
            dry_run=_env_bool("DRY_RUN", False),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
            fuzzy_match_threshold=int(os.getenv("FUZZY_MATCH_THRESHOLD", "85")),
            serper_api_key=os.getenv("SERPER_API_KEY", "").strip() or None,
            serper_max_queries=int(os.getenv("SERPER_MAX_QUERIES", "4")),
            serper_num_results=int(os.getenv("SERPER_NUM_RESULTS", "8")),
            notify_email_enabled=_env_bool("NOTIFY_EMAIL_ENABLED", False),
            notify_email_from=os.getenv("NOTIFY_EMAIL_FROM", "").strip() or None,
            notify_email_recipients=tuple(
                e.strip()
                for e in os.getenv(
                    "NOTIFY_EMAIL_RECIPIENTS",
                    "jtoes26@gmail.com,jtoes@securitytraders.org,ericlluhen@gmail.com,emarquez@securitytraders.org",
                ).split(",")
                if e.strip()
            ),
            smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER", "").strip() or None,
            smtp_password=os.getenv("SMTP_PASSWORD", "").strip() or os.getenv("GMAIL_APP_PASSWORD", "").strip() or None,
            http_timeout_seconds=int(os.getenv("HTTP_TIMEOUT_SECONDS", "30")),
            http_user_agent=os.getenv(
                "HTTP_USER_AGENT",
                "STA-Leads-Bot/1.0 (+https://github.com/sta-leads)",
            ),
        )


def get_settings() -> Settings:
    return Settings.from_env()
