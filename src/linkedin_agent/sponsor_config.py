"""Load configurable sponsor / target firm lists."""

from __future__ import annotations

import csv
import json
import logging
import re
from pathlib import Path

logger = logging.getLogger("sta_leads.linkedin_agent.sponsors")


def _clean_sponsor_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name.strip())
    # Strip parenthetical notes: "Clear Street (Open Call)" -> "Clear Street"
    name = re.sub(r"\s*\([^)]*\)\s*", " ", name).strip()
    return name


def load_sponsors_from_csv(path: Path) -> list[str]:
    if not path.exists():
        logger.warning("Sponsors CSV not found: %s", path)
        return []

    names: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return []

        # Support "Company", "firm_name", or first column
        col = None
        for candidate in ("Company", "company", "firm_name", "Firm Name", "Sponsor"):
            if candidate in reader.fieldnames:
                col = candidate
                break
        if col is None:
            col = reader.fieldnames[0]

        for row in reader:
            raw = (row.get(col) or "").strip()
            if raw:
                names.append(_clean_sponsor_name(raw))

    return sorted(set(names))


def load_sponsors_from_json(path: Path) -> list[str]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return sorted(set(_clean_sponsor_name(str(x)) for x in payload if str(x).strip()))
    if isinstance(payload, dict):
        return sorted(set(_clean_sponsor_name(str(x)) for x in payload.get("sponsors", []) if str(x).strip()))
    return []


def load_sponsors_from_google_sheets() -> list[str]:
    try:
        from src.config.settings import get_settings
        from src.sheets.client import SheetsClient

        settings = get_settings()
        if not settings.sta_sponsors_spreadsheet_id:
            return []
        client = SheetsClient(settings)
        names = client.read_sponsor_firm_names()
        return sorted(set(_clean_sponsor_name(n) for n in names if n.strip()))
    except Exception as exc:
        logger.warning("Could not load sponsors from Google Sheets: %s", exc)
        return []


def load_sponsor_firms(
    *,
    csv_path: Path,
    json_path: Path | None = None,
    use_google_sheets: bool = True,
) -> list[str]:
    """Merge sponsor names from CSV, optional JSON override, and Google Sheets."""
    names: set[str] = set()

    names.update(load_sponsors_from_csv(csv_path))
    if json_path:
        names.update(load_sponsors_from_json(json_path))
    if use_google_sheets:
        names.update(load_sponsors_from_google_sheets())

    result = sorted(n for n in names if len(n) >= 2)
    logger.info("Loaded %d sponsor firms for competitor discovery", len(result))
    return result
