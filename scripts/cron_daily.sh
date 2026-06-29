#!/usr/bin/env bash
# Example cron wrapper — run daily at 9:00 AM America/New_York
# Install: crontab -e
# 0 9 * * * /Users/ericmarquez/STA\ Leads/STA-Leads/scripts/cron_daily.sh >> /Users/ericmarquez/STA\ Leads/STA-Leads/logs/cron.log 2>&1

set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"

export TZ=America/New_York
source "$PROJECT_DIR/.venv/bin/activate"
python scripts/run_daily.py
