#!/usr/bin/env python3
"""Manual daily workflow entrypoint."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.main.pipeline import run_daily_workflow


if __name__ == "__main__":
    run_daily_workflow()
