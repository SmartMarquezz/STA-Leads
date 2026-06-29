# Source Strategy

This document describes how STA Leads gathers and validates candidate firms.

## Layered source model

The workflow uses multiple independent source modules (`src/sources/`). Each module returns `LeadCandidate` objects that are merged by firm name before validation.

### Priority tiers

| Tier | Modules | Purpose |
|------|---------|---------|
| 1 — ETF issuer directory | `etf_issuer_directory_source.py` | 45+ boutique/mid-tier ETF issuers + ecosystem (Clear Street, Archax, Hashdex, Tuttle, etc.) |
| 2 — Industry news & newsletters | `industry_news_source.py` | JLN, Markets Media, ETF Trends/Strategy, Nasdaq ETFs, Waters, The TRADE, Finextra, CoinDesk, Blockworks, + listing scrape |
| 3 — Infrastructure directories | `fix_community_source.py` | FIX Trading Community member directory + curated capital-markets firms |
| 4 — Regulatory references | `regulatory_source.py` | FINRA/SEC-context broker-dealers and ATS operators |
| 5 — ETF / exchange ecosystem | `etf_exchange_source.py` | ETF issuers, exchanges, institutional brokers |
| 6 — Web search (optional) | `serper_source.py` | Deeper daily discovery via Serper.dev when `SERPER_API_KEY` is set |

## Candidate gathering (Stage 1)

Each source:

1. Fetches public RSS, HTML, or API content
2. Extracts firm names from titles, member lists, or structured data
3. Applies keyword classification for asset and firm-type buckets
4. Attaches `SourceReference` metadata (name + URL)

Curated evergreen lists supplement live scraping to ensure daily runs produce candidates even when RSS feeds are quiet.

## Validation (Stage 2)

After merge, `CandidateEnricher` (`src/sources/enrichment.py`):

1. Attempts to resolve a canonical website
2. Fetches the firm website for confirming signals
3. Re-classifies asset buckets and firm types from page content
4. Extracts or estimates employee count
5. Builds the Rationale / Source field

A candidate must have:

- At least one asset bucket: Equity, Options, or ETF
- At least one firm type: Exchange, Market Maker, Retail, Vendor, or Broker-Dealer
- Employee count ≥ 50 **or** credible estimate noted in rationale

## Risk screening (Stage 2b)

`src/risk/screening.py` disqualifies firms with:

- Obvious sanctions-list indicators
- Major scandal patterns (fraud, indictment, SEC enforcement + fraud) in the last 12 months

Non-disqualifying negative context is noted in the Notes column.

## Deduplication (Stage 3)

See [dedupe.md](./dedupe.md). Clients sheet column A is authoritative.

## Scoring and ranking (Stage 4)

`src/scoring/ranker.py` scores each valid candidate:

**Positive signals**

- Multiple asset and firm-type bucket matches
- US geography
- Multiple confirming sources
- Official website confirmed
- Employee count confirmed or credibly estimated
- Recent industry visibility

**Negative signals**

- Duplicate or related-entity status
- Risk flags
- Unknown employee count
- Below size threshold

Top-scoring net-new candidates are selected up to `MAX_DAILY_LEADS` (default 10).

## Append (Stage 5)

Selected rows are appended to **STA Leads → Daily Leads** with append-only semantics. Related entities may be appended separately and do not count toward the daily 10.

## Recommended production enhancement

Set `SERPER_API_KEY` for Serper.dev web search. This significantly improves daily discovery depth beyond RSS and static directories, while keeping the workflow fully automated.

Example queries run daily:

- US equity/options/ETF market makers
- Retail broker-dealers with ETF/options platforms
- FIX protocol trading technology vendors
- US ATS operators

## Source maintenance

- Review curated lists quarterly for stale firms or acquisitions
- Monitor RSS feed URLs for changes
- Add new conference sponsor URLs as events rotate
- Extend keyword maps in `src/sources/base.py` when new product categories emerge
