"""APScheduler-based daily runner for 9:00 AM America/New_York."""

from __future__ import annotations

import logging
import signal
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from pytz import timezone

from src.config.settings import get_settings
from src.main.pipeline import run_daily_workflow
from src.utils.logging import setup_logging

logger = logging.getLogger("sta_leads.scheduler")


def start_scheduler() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    tz = timezone(settings.timezone)

    scheduler = BlockingScheduler(timezone=tz)
    scheduler.add_job(
        run_daily_workflow,
        trigger=CronTrigger(hour=9, minute=0, timezone=tz),
        id="sta_daily_leads",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    def shutdown(signum, frame):
        logger.info("Shutdown signal received; stopping scheduler")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logger.info("Scheduler started. Next run daily at 09:00 %s", settings.timezone)
    scheduler.start()


if __name__ == "__main__":
    start_scheduler()
