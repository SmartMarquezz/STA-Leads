# STA Leads — One-Time Setup

Service account email:

```
sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com
```

## What you need to provide (2 items)

### 1. Service account JSON key

The email alone is not enough — the bot needs the **JSON key file** with the private key.

1. Open [Google Cloud Service Accounts](https://console.cloud.google.com/iam-admin/serviceaccounts?project=gen-lang-client-0056986408)
2. Click **sta-leads**
3. **Keys** → **Add Key** → **Create new key** → **JSON**
4. Save the downloaded file (usually to Downloads)

Then run:

```bash
cd "/Users/ericmarquez/STA Leads/STA-Leads"
source .venv/bin/activate
python scripts/find_service_account_key.py
```

This copies the key to `credentials/service-account.json`.

### 2. STA clients spreadsheet ID

Paste the ID from your existing STA clients Google Sheet URL:

```
https://docs.google.com/spreadsheets/d/<THIS_PART>/edit
```

Edit `.env`:

```bash
STA_CLIENTS_SPREADSHEET_ID=<your-clients-sheet-id>
STA_CLIENTS_SHEET_NAME=Sheet1   # change if your tab name differs
```

## Share both sheets with the service account

For **both** the clients sheet and the leads output sheet, click **Share** and add:

```
sta-leads@gen-lang-client-0056986408.iam.gserviceaccount.com
```

Grant **Editor** access.

## Finish bootstrap

```bash
python scripts/bootstrap_google.py
python scripts/setup_check.py
python scripts/run_dry_run.py
python scripts/run_daily.py
```

`bootstrap_google.py` will create the **STA Leads** output spreadsheet if `STA_LEADS_SPREADSHEET_ID` is empty.

## Enable daily scheduling (macOS)

After a successful manual run:

```bash
chmod +x scripts/install_launchd.sh
./scripts/install_launchd.sh
```

This installs a launchd job for **9:00 AM America/New_York** daily.

## Optional: Serper web search

Add to `.env` for deeper daily lead discovery:

```bash
SERPER_API_KEY=your-key-from-serper.dev
```
