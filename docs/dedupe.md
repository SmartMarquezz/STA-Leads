# Dedupe Logic

This document describes how STA Leads prevents duplicate firms from being appended.

## Exclusion authority

1. **STA clients source sheet — column A** is the highest-priority exclusion list.
2. **STA Leads / Daily Leads — Firm Name column** is the second exclusion list.

Any recognizable version of an existing brand in either list is treated as a duplicate.

## Matching layers

The dedupe engine in `src/matching/dedupe.py` applies checks in order:

| Layer | Description | Example |
|-------|-------------|---------|
| Raw exact | Case-insensitive string equality | `Virtu Financial` = `virtu financial` |
| Normalized exact | Lowercase, trim, remove punctuation, normalize `&` → `and`, strip legal suffixes | `Virtu Financial LLC` = `Virtu Financial` |
| Punctuation-insensitive | Remove all non-alphanumeric characters | `J.P. Morgan` = `JPMorgan` |
| Suffix-insensitive | Shorter normalized name is prefix of longer | `Citadel` vs `Citadel Securities` |
| Parent-brand heuristic | Shared distinctive token with subset relationship | `Interactive Brokers LLC` vs `Interactive Brokers Group` |
| Fuzzy match | `rapidfuzz` ratio / token-set / token-sort ≥ threshold (default 85) | `Susquehanna Intl Group` vs `Susquehanna International Group` |

## Normalization details

For matching only (not for output):

- Lowercase and trim whitespace
- Remove punctuation
- Normalize `&` to `and`
- Strip parenthetical alternate names: `Jane Street (JS)` → `Jane Street`
- Remove legal suffixes: Inc, LLC, Ltd, PLC, Corp, Corporation, Company, Co, LP, LLP, AG, SA, GmbH, BV, NV
- Optionally strip noise tokens: Group, Holdings, Securities, Capital, Financial, Markets, Technologies, Systems, Partners, Advisors, Management, Exchange, Brokerage, Investments, International, Global, USA, US

Multiple normalized variants are generated (with and without noise tokens).

## Related entities (non-counting)

If a candidate is **not** a duplicate but is **clearly related** to an existing STA firm:

- It may still be appended
- It **does not count** toward the daily 10 net-new leads
- `Notes` must explain the relationship and difference

Related detection uses a lower fuzzy threshold (default: main threshold − 10, minimum 70) plus parent-brand heuristics.

## Configuration

```bash
FUZZY_MATCH_THRESHOLD=85   # 0-100, higher = stricter
```

## Operational guidance

- When in doubt, treat as duplicate. STA relationship ownership is brand-level.
- If two entities are distinct enough to pursue separately (e.g., exchange vs technology subsidiary), log as related with explicit Notes.
- Never append a firm that appears in column A of the clients sheet under any recognizable variant.
