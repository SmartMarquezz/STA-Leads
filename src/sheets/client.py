"""Google Sheets API client for STA clients and leads sheets."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from src.config.settings import FIRM_NAME_COLUMN_INDEX, LEAD_STATUS_COLUMN_INDEX, OUTPUT_HEADERS, REACHED_OUT_COLUMN_INDEX, Settings

logger = logging.getLogger("sta_leads.sheets")
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class SheetsClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.service = self._build_service(settings)

    def _build_service(self, settings: Settings):
        if settings.google_service_account_json:
            info = json.loads(settings.google_service_account_json)
            credentials = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
        else:
            cred_path = settings.google_credentials_path
            if not cred_path or not Path(cred_path).exists():
                raise FileNotFoundError(
                    "Google credentials not found. Set GOOGLE_APPLICATION_CREDENTIALS "
                    "or GOOGLE_SERVICE_ACCOUNT_JSON."
                )
            credentials = service_account.Credentials.from_service_account_file(cred_path, scopes=SCOPES)
        return build("sheets", "v4", credentials=credentials, cache_discovery=False)

    def _spreadsheet(self):
        return self.service.spreadsheets()

    def get_sheet_titles(self, spreadsheet_id: str) -> list[str]:
        meta = self._spreadsheet().get(spreadsheetId=spreadsheet_id).execute()
        return [sheet["properties"]["title"] for sheet in meta.get("sheets", [])]

    def ensure_leads_sheet(self) -> None:
        titles = self.get_sheet_titles(self.settings.sta_leads_spreadsheet_id)
        if self.settings.sta_leads_sheet_name not in titles:
            logger.info("Creating missing tab: %s", self.settings.sta_leads_sheet_name)
            body = {
                "requests": [
                    {
                        "addSheet": {
                            "properties": {"title": self.settings.sta_leads_sheet_name},
                        }
                    }
                ]
            }
            self._spreadsheet().batchUpdate(
                spreadsheetId=self.settings.sta_leads_spreadsheet_id,
                body=body,
            ).execute()

        existing = self.read_leads_rows(include_header=True)
        if not existing:
            logger.info("Writing headers to %s", self.settings.sta_leads_sheet_name)
            self._append_values(
                self.settings.sta_leads_spreadsheet_id,
                f"'{self.settings.sta_leads_sheet_name}'!A1",
                [OUTPUT_HEADERS],
            )
            self._format_reached_out_checkbox_column()

    def read_client_firm_names(self) -> list[str]:
        range_name = f"'{self.settings.sta_clients_sheet_name}'!A:A"
        values = self._get_values(self.settings.sta_clients_spreadsheet_id, range_name)
        names: list[str] = []
        for row in values:
            if row and row[0].strip():
                names.append(row[0].strip())
        logger.info("Loaded %d client exclusion names", len(names))
        return names

    def read_sponsor_firm_names(self) -> list[str]:
        if not self.settings.sta_sponsors_spreadsheet_id:
            return []
        sheet = self.settings.sta_sponsors_sheet_name
        range_name = f"'{sheet}'!A:A"
        try:
            values = self._get_values(self.settings.sta_sponsors_spreadsheet_id, range_name)
        except HttpError as exc:
            logger.warning("Could not read sponsors sheet '%s': %s", sheet, exc)
            return []
        names = [row[0].strip() for row in values if row and row[0].strip()]
        # Skip header row if present
        if names and names[0].lower() in {"firm", "firm name", "company", "sponsor", "sponsors"}:
            names = names[1:]
        logger.info("Loaded %d STA sponsor exclusion names", len(names))
        return names

    def read_leads_firm_names(self) -> list[str]:
        rows = self.read_leads_rows(include_header=False)
        names = [row[FIRM_NAME_COLUMN_INDEX] for row in rows if len(row) > FIRM_NAME_COLUMN_INDEX and row[FIRM_NAME_COLUMN_INDEX].strip()]
        logger.info("Loaded %d existing lead names", len(names))
        return names

    def read_leads_rows(self, *, include_header: bool = False) -> list[list[str]]:
        range_name = f"'{self.settings.sta_leads_sheet_name}'!A:K"
        values = self._get_values(self.settings.sta_leads_spreadsheet_id, range_name)
        if not values:
            return []
        if include_header:
            return values
        return values[1:] if len(values) > 1 else []

    def read_lead_feedback_rows(self) -> list[list[str]]:
        """Data rows that may include Lead Status column."""
        return self.read_leads_rows(include_header=False)

    def append_leads(self, rows: list[list[Any]]) -> int:
        if not rows:
            return 0
        range_name = f"'{self.settings.sta_leads_sheet_name}'!A:K"
        result = self._append_values(self.settings.sta_leads_spreadsheet_id, range_name, rows)
        updated = result.get("updates", {}).get("updatedRows", len(rows))
        logger.info("Appended %d rows to %s", updated, self.settings.sta_leads_sheet_name)
        return int(updated)

    def _format_reached_out_checkbox_column(self) -> None:
        try:
            meta = self._spreadsheet().get(spreadsheetId=self.settings.sta_leads_spreadsheet_id).execute()
            sheet_id = None
            for sheet in meta.get("sheets", []):
                if sheet["properties"]["title"] == self.settings.sta_leads_sheet_name:
                    sheet_id = sheet["properties"]["sheetId"]
                    break
            if sheet_id is None:
                return

            body = {
                "requests": [
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": sheet_id,
                                "startRowIndex": 1,
                                "startColumnIndex": REACHED_OUT_COLUMN_INDEX,
                                "endColumnIndex": REACHED_OUT_COLUMN_INDEX + 1,
                            },
                            "cell": {"dataValidation": {"condition": {"type": "BOOLEAN"}}},
                            "fields": "dataValidation",
                        }
                    }
                ]
            }
            self._spreadsheet().batchUpdate(
                spreadsheetId=self.settings.sta_leads_spreadsheet_id,
                body=body,
            ).execute()
        except HttpError as exc:
            logger.warning("Could not apply checkbox formatting: %s", exc)

    def _get_values(self, spreadsheet_id: str, range_name: str) -> list[list[str]]:
        result = (
            self._spreadsheet()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=range_name, majorDimension="ROWS")
            .execute()
        )
        return result.get("values", [])

    def _append_values(self, spreadsheet_id: str, range_name: str, values: list[list[Any]]) -> dict:
        return (
            self._spreadsheet()
            .values()
            .append(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": values},
            )
            .execute()
        )

    def test_connection(self) -> dict[str, Any]:
        clients_titles = self.get_sheet_titles(self.settings.sta_clients_spreadsheet_id)
        leads_titles = self.get_sheet_titles(self.settings.sta_leads_spreadsheet_id)
        client_names = self.read_client_firm_names()
        sponsor_names = self.read_sponsor_firm_names()
        lead_names = self.read_leads_firm_names()
        return {
            "clients_spreadsheet_tabs": clients_titles,
            "leads_spreadsheet_tabs": leads_titles,
            "client_exclusion_count": len(client_names),
            "sponsor_exclusion_count": len(sponsor_names),
            "existing_leads_count": len(lead_names),
            "clients_sheet_found": self.settings.sta_clients_sheet_name in clients_titles,
            "leads_sheet_found": self.settings.sta_leads_sheet_name in leads_titles,
            "sponsors_sheet_configured": bool(self.settings.sta_sponsors_spreadsheet_id),
        }
