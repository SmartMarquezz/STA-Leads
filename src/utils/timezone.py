"""Timezone helpers for America/New_York scheduling and date formatting."""

from __future__ import annotations

from datetime import datetime

import pytz


def get_run_date(timezone_name: str = "America/New_York") -> str:
    tz = pytz.timezone(timezone_name)
    return datetime.now(tz).strftime("%Y-%m-%d")


def now_in_timezone(timezone_name: str = "America/New_York") -> datetime:
    tz = pytz.timezone(timezone_name)
    return datetime.now(tz)
