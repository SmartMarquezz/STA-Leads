#!/usr/bin/env python3
"""Test Google Sheets connectivity and exclusion/lead reads."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config.settings import get_settings
from src.sheets.client import SheetsClient
from src.utils.logging import setup_logging


def main() -> int:
    settings = get_settings()
    setup_logging(settings.log_level)
    client = SheetsClient(settings)
    result = client.test_connection()
    print(json.dumps(result, indent=2))

    if not result["clients_sheet_found"]:
        print(
            f"WARNING: clients tab '{settings.sta_clients_sheet_name}' not found.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
