# STA Leads — Daily Lead Generation Automation

Production-grade daily workflow that finds up to 10 net-new lead firms for STA and appends them to Google Sheets.

## Stack choice: Python

Python was chosen over Node.js for this project because:

- **Scraping and parsing** — `httpx`, `BeautifulSoup`, and `feedparser` provide mature, reliable ingestion for RSS feeds, member directories, and firm websites.
- **Text matching** — `rapidfuzz` delivers production-quality fuzzy dedupe with minimal code.
- **Google Sheets** — Official `google-api-python-client` is stable and well-documented for service-account auth.
- **Scheduling** — `APScheduler` with `pytz` handles America/New_York cron cleanly; local cron and cloud schedulers are equally straightforward.
- **Maintainability** — Modular pipeline stages map naturally to Python packages for a long-running automation.

---

## What it does

Every day at **9:00 AM America/New_York**:

1. Reads exclusion firms from the **STA clients** sheet (column A only)
2. Reads existing firms from **STA Leads → Daily Leads**
3. Gathers candidates from layered industry sources
4. Validates bucket fit, size, and credibility
5. Deduplicates conservatively against clients and prior leads
6. Screens for sanctions/scandal risk
7. Scores and ranks candidates
8. Appends up to 10 **net-new** leads (fewer if quality is insufficient)
9. Optionally appends related entities separately (do not count toward 10)

The workflow runs silently — it updates the Google Sheet and writes logs only.

---

## Project structure

```
STA-Leads/
├── src/
│   ├── config/          # Environment settings
│   ├── sources/         # RSS, FIX, FINRA, ETF, Serper ingestion
│   ├── matching/        # Dedupe engine
│   ├── scoring/         # Ranking heuristics
│   ├── risk/            # Sanctions/scandal screening
│   ├── sheets/          # Google Sheets read/write
│   ├── main/            # Pipeline + scheduler
│   └── utils/           # Logging, HTTP, timezone
├── scripts/             # Runnable entrypoints
├── docs/                # Dedupe + source strategy docs
├── logs/                # Daily log files
├── credentials/         # Service account JSON (gitignored)
├── .env.example
├── requirements.txt
└── pyproject.toml
```

---

## Google setup (manual steps)

Complete these steps before running the workflow.

### 1. Enable Google Sheets API

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (e.g. `sta-leads`) or select an existing one
3. Navigate to **APIs & Services → Library**
4. Search for **Google Sheets API**
5. Click **Enable**

You do **not** need Google Drive API for basic read/write if you share sheets directly with the service account email.

### 2. Create a service account

1. Go to **APIs & Services → Credentials**
2. Click **Create Credentials → Service Account**
3. Name it (e.g. `sta-leads-bot`)
4. Click **Create and Continue** (no special roles required)
5. Click **Done**
6. Open the service account → **Keys → Add Key → Create new key → JSON**
7. Download the JSON file

### 3. Store credentials

```bash
mkdir -p credentials
mv ~/Downloads/your-service-account.json credentials/service-account.json
chmod 600 credentials/service-account.json
```

Alternatively, paste the JSON into the `GOOGLE_SERVICE_ACCOUNT_JSON` environment variable (useful for CI/containers).

### 4. Create or identify spreadsheets

You need two spreadsheets (they can be the same file or different):

| Spreadsheet | Tab | Purpose |
|-------------|-----|---------|
| STA clients source | Your clients tab (e.g. `Sheet1`) | **Column A only** = master exclusion list |
| STA Leads | `Daily Leads` | Output destination (created automatically) |

Copy each spreadsheet ID from the URL:

```
https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/edit
```

### 5. Share sheets with the service account

Open each spreadsheet → **Share** → add the service account email from the JSON file:

```
sta-leads-bot@your-project.iam.gserviceaccount.com
```

Grant **Editor** access so the bot can create tabs, append rows, and apply checkbox formatting.

### 6. Configure environment

```bash
cp .env.example .env
```

Edit `.env`:

```bash
GOOGLE_APPLICATION_CREDENTIALS=./credentials/service-account.json
STA_CLIENTS_SPREADSHEET_ID=your-clients-spreadsheet-id
STA_CLIENTS_SHEET_NAME=Sheet1
STA_LEADS_SPREADSHEET_ID=your-leads-spreadsheet-id
STA_LEADS_SHEET_NAME=Daily Leads
SERPER_API_KEY=your-serper-key   # recommended for production
```

---

## Environment variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GOOGLE_APPLICATION_CREDENTIALS` | Yes* | `./credentials/service-account.json` | Path to service account JSON |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Yes* | — | Inline JSON (alternative to file path) |
| `STA_CLIENTS_SPREADSHEET_ID` | Yes | — | Clients exclusion spreadsheet ID |
| `STA_CLIENTS_SHEET_NAME` | No | `Sheet1` | Clients tab name |
| `STA_LEADS_SPREADSHEET_ID` | Yes | — | Leads output spreadsheet ID |
| `STA_LEADS_SHEET_NAME` | No | `Daily Leads` | Leads tab name |
| `MAX_DAILY_LEADS` | No | `10` | Max net-new leads per run |
| `MIN_EMPLOYEE_COUNT` | No | `50` | Minimum employees (or credible estimate) |
| `TIMEZONE` | No | `America/New_York` | Date/timezone for Date column |
| `DRY_RUN` | No | `false` | If true, skip sheet writes |
| `LOG_LEVEL` | No | `INFO` | Logging verbosity |
| `FUZZY_MATCH_THRESHOLD` | No | `85` | Dedupe fuzzy match threshold (0–100) |
| `SERPER_API_KEY` | No | — | Serper.dev API key for web search |
| `HTTP_TIMEOUT_SECONDS` | No | `30` | HTTP request timeout |
| `HTTP_USER_AGENT` | No | `STA-Leads-Bot/1.0` | User-Agent header |

\* Provide either `GOOGLE_APPLICATION_CREDENTIALS` or `GOOGLE_SERVICE_ACCOUNT_JSON`.

---

## Installation

See **[SETUP.md](./SETUP.md)** for the one-time setup checklist using the STA service account:

`sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com`

```bash
cd "/Users/ericmarquez/STA Leads/STA-Leads"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# or: pip install -e .
cp .env.example .env
# Complete setup: see SETUP.md
python scripts/find_service_account_key.py
python scripts/bootstrap_google.py
python scripts/setup_check.py
```

---

## Commands

### Test Google Sheets connection

```bash
python scripts/test_sheets_connection.py
```

Expected output includes tab names, client exclusion count, and existing leads count.

### Dry run (no sheet writes)

```bash
python scripts/run_dry_run.py
```

Review `logs/sta_leads_YYYYMMDD.log` for full run statistics.

### Manual run (live append)

```bash
python scripts/run_daily.py
```

### Start built-in scheduler (9:00 AM ET daily)

```bash
python scripts/start_scheduler.py
```

Keep this process running via `systemd`, `launchd`, Docker, or a process manager.

### Local cron (macOS/Linux)

Make the wrapper executable:

```bash
chmod +x scripts/cron_daily.sh
```

Add to crontab (`crontab -e`):

```cron
0 9 * * * /Users/ericmarquez/STA\ Leads/STA-Leads/scripts/cron_daily.sh >> /Users/ericmarquez/STA\ Leads/STA-Leads/logs/cron.log 2>&1
```

Cron uses the system timezone unless you set `TZ=America/New_York` in the script (already included in `cron_daily.sh`).

### Production scheduler examples

**GitHub Actions** (`.github/workflows/daily-leads.yml`):

```yaml
name: STA Daily Leads
on:
  schedule:
    - cron: "0 14 * * *"   # 9:00 AM ET = 14:00 UTC (adjust for DST)
  workflow_dispatch:

jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r requirements.txt
      - run: python scripts/run_daily.py
        env:
          GOOGLE_SERVICE_ACCOUNT_JSON: ${{ secrets.GOOGLE_SERVICE_ACCOUNT_JSON }}
          STA_CLIENTS_SPREADSHEET_ID: ${{ secrets.STA_CLIENTS_SPREADSHEET_ID }}
          STA_LEADS_SPREADSHEET_ID: ${{ secrets.STA_LEADS_SPREADSHEET_ID }}
          SERPER_API_KEY: ${{ secrets.SERPER_API_KEY }}
```

**Railway / Render / Fly.io** — deploy as a worker service running `python scripts/start_scheduler.py`, or trigger via platform cron calling `python scripts/run_daily.py`.

---

## Output sheet format

**Spreadsheet:** STA Leads  
**Tab:** Daily Leads

| Column | Field | Rules |
|--------|-------|-------|
| A | Firm Name | Official or most recognized brand |
| B | LinkedIn | LinkedIn company URL |
| C | Country / Region | Concise geography |
| D | Asset Buckets | Comma-separated: Equity, Options, ETF |
| E | Firm Type | Comma-separated: Exchange, Market Maker, Retail, Vendor, Broker-Dealer |
| F | Firm Summary | 1–2 lines |
| G | Reached Out? | Empty checkbox — you fill in |
| H | Date | YYYY-MM-DD in America/New_York |
| I | Notes | Auto-generated lead notes; affiliate/related-entity context |
| J | Rationale / Source | Rationale + source URLs; note inferred fields |

Append-only. Never overwrites or deletes existing rows.

---

## Logging

Each run logs:

- Run start/end
- Sources queried
- Candidates found
- Rejected for duplicates
- Rejected for risk
- Rejected for validation
- Net-new appended count
- Related entities appended count
- Why fewer than 10 were appended

Logs are written to `logs/sta_leads_YYYYMMDD.log` and stdout.

---

## Documentation

- [Dedupe logic](./docs/dedupe.md) — normalization, fuzzy matching, related entities
- [Source strategy](./docs/sources.md) — ingestion tiers, validation, scoring

---

## Edge cases handled

- Punctuation and legal-suffix variants (Inc, LLC, Ltd, etc.)
- Parent/subsidiary and former-name overlap
- Repeated leads across prior days
- Uncertain employee counts (estimated with rationale note)
- Multiple bucket assignments
- Low-volume days (< 10 strong leads)
- Related entities logged separately from the daily 10

---

## Serper API (recommended)

For production-quality daily discovery beyond RSS and static directories:

1. Sign up at [serper.dev](https://serper.dev)
2. Add `SERPER_API_KEY` to `.env`

Without this key, the workflow still runs using RSS feeds, FIX directory, regulatory lists, and curated ETF/exchange sources.

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `FileNotFoundError` for credentials | Set `GOOGLE_APPLICATION_CREDENTIALS` or place JSON at `credentials/service-account.json` |
| `403 Permission denied` | Share both spreadsheets with the service account email as Editor |
| `STA_CLIENTS_SHEET_NAME not found` | Update `STA_CLIENTS_SHEET_NAME` in `.env` to match your clients tab |
| Zero candidates appended | Normal on first run if clients sheet already contains most industry firms; enable Serper or review logs |
| RSS feed warnings | Non-fatal; other sources still contribute candidates |

---

## License

Internal STA automation — not for public distribution.
