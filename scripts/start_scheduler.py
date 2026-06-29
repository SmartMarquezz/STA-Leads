#!/usr/bin/env python3
"""Start APScheduler for daily 9:00 AM America/New_York runs."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.main.scheduler import start_scheduler


if __name__ == "__main__":
    start_scheduler()
