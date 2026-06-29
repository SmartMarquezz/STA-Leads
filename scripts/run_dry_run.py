#!/usr/bin/env python3
"""Dry-run entrypoint — logs actions without writing to Google Sheets."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")
os.environ["DRY_RUN"] = "true"

from src.main.pipeline import run_daily_workflow


if __name__ == "__main__":
    run_daily_workflow()
