# STA Leads — Lead Targeting Rules

These rules refine daily lead selection based on STA team feedback and business priorities.

## Primary goal

Find **net-new firms** for STA outreach, with **ETF issuers and ETF-focused ecosystem players** as the top priority segment. Equity and options firms are still in scope, but ETF leads are scarce and should dominate the daily 10 when available.

## Hard exclusions (never append)

1. **STA Clients** sheet — column A firm names
2. **STA's Sponsors → 2026 sponsors** tab — all listed sponsors (existing STA relationships)
3. **Daily Leads** — any firm already logged (fuzzy dedupe)
4. Firms failing validation (size, credibility, risk)

## Lead Status feedback (column K)

Co-founders rate each lead **Yes** or **No** in the **Lead Status** column.

- **Yes** = strong industry fit on paper; use to **steer search and scoring** toward similar profiles
- **No** = poor fit for STA's current priorities; **deprioritize** similar profiles
- Insider/disqualifying context (already a sponsor, client, etc.) may not be visible to automation — sponsors sheet + clients sheet handle most of this

**Reference from initial review (2026-06-15):**

| Firm | Lead Status | Notes |
|------|-------------|-------|
| Roundhill Investments | Yes | Only truly qualified net-new lead — **ETF issuer/sponsor** |
| Interactive Brokers | No | Large retail broker — crowded segment |
| Pershing LLC | No | Clearing/custody — crowded segment |
| BOX Exchange | No | Major exchange — crowded segment |
| Others marked Yes | Yes | Industry-qualified but disqualified by insider STA context |

## Scoring priorities

### Boost (+)

- ETF issuer, ETF sponsor, ETF provider, thematic/index ETF language
- ETF ecosystem: authorized participants, ETF data/analytics, ETF servicing
- Profiles similar to **Lead Status = Yes** rows (tokens, asset buckets, firm types)
- US-focused firms with confirmed website and multiple sources

### Deprioritize (−)

- Major exchanges and exchange groups (unless clearly ETF-issuer subsidiary)
- Large retail brokers without ETF issuer focus
- Clearing/custody firms without ETF issuer focus
- Profiles similar to **Lead Status = No** rows

## Daily selection quota

- Target: **10 net-new leads** per day (`MAX_DAILY_LEADS`)
- Minimum **6 ETF-focused leads** when enough candidates exist (`MIN_ETF_LEADS`)
- Fill remaining slots with best non-ETF candidates

## Sources (priority order)

1. ETF / exchange curated directory (`etf_exchange_source.py`)
2. RSS (including ETF Trends)
3. FIX community directory
4. Regulatory / broker lists
5. Serper web search (ETF-weighted query rotation, credit-efficient)

## Serper

- Default: 2 queries/day, 5 results each (~2 credits/day)
- Queries rotate through an **ETF-first** pool
- Do not run manual live searches outside the scheduled 9:00 AM ET job unless explicitly requested

## Email notification

After each successful daily append, send email to configured recipients with a direct link to the Daily Leads spreadsheet.

Requires SMTP credentials in `.env` (Gmail app password recommended).
