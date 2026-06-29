"""Extract firm candidates from industry news headlines and article text."""

from __future__ import annotations

import re

from src.sources.base import (
    classify_asset_buckets,
    classify_firm_types,
    clean_firm_name,
    infer_country_region,
)
from src.sources.models import LeadCandidate
from src.utils.http import FIRM_SUFFIX_PATTERN, is_plausible_firm_name

HEADLINE_VERB_PATTERN = re.compile(
    r"^([A-Z][\w&*']+(?:\s+(?:[A-Z][\w&*']+|ETFs?|LLC|Inc\.?|L\.P\.)){0,3})\s+"
    r"(?:Advances|Launches|Announces|Expands|Partners|Raises|Acquires|Joins|"
    r"Opens|Names|Appoints|Reports|Seeks|Files|Lists|Debuts|Introduces|"
    r"Executes|Closes|Signs|Unveils|Releases|Completes|Hires|Wins|Gets|"
    r"Moves|Taps|Adds|Enters|Targets|Strengthens|Extends|Deepens|Selects|"
    r"Chooses|Picks|Brings|Builds|Creates|Starts|Begins|Continues|Maintains|"
    r"Updates|Upgrades|Integrates|Connects|Deploys|Offers|Provides|"
    r"Clearing|Expanding|Growing|Leading)",
    re.I,
)

# Issuer-style: "Roundhill ETFs", "Global X ETFs" — not headline fragments.
ETF_BRAND_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z0-9&\-']+(?:\s+[A-Z][A-Za-z0-9&\-']+){0,2}\s+ETFs)\b"
)

ASSET_MGMT_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z0-9&\-']+(?:\s+[A-Z][A-Za-z0-9&\-']+){0,3}\s+"
    r"(?:Asset Management|Investments|Investment Management|Capital Management|"
    r"Financial|Securities|Clearing|Execution|Exchange|Markets|Trading Systems))\b"
)

CLEARING_EXEC_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z0-9&\-']+(?:\s+[A-Z][A-Za-z0-9&\-']+){0,3}\s+"
    r"(?:Clearing|Execution|Securities|Capital|Markets|Trading))\b"
)

JUNK_FIRM_PHRASES = {
    "authorized participant",
    "authorized participants",
    "exchange-traded funds",
    "exchange traded funds",
    "exchange-traded fund",
    "high-frequency trading",
    "high frequency trading",
    "financial services",
    "daily digest",
    "market pulse",
    "market watch",
    "look ahead",
    "weekly recap",
    "morning note",
    "options look",
    "jln options",
    "curatia daily",
    "forefront fintech",
    "fintech digest",
    "coin-picking",
    "why coin",
    "united states",
    "new york",
    "wall street",
    "federal reserve",
    "sec charges",
    "finra fines",
    "prediction markets",
    "introduces prediction",
    "heavy assets",
    "quiet revival",
    "add diversification",
    "june rebalance",
    "rebalance the",
    "low obsolescence",
    "smid-cap etf",
    "technology etf",
    "biotech etf",
    "active tech etf",
    "vestas wind",
    "mattamy homes",
}

# Headline words that should never appear in an extracted firm name.
HEADLINE_NOISE_WORDS = {
    "add", "as", "heavy", "assets", "low", "quiet", "revival", "obsolescence",
    "rebalance", "diversification", "introduces", "prediction", "markets",
    "homes", "wind", "june", "halx", "the", "with", "this", "that", "from",
    "into", "over", "under", "after", "before", "amid", "via", "using",
}

MONTH_TOKENS = {
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
}

# Feed-specific defaults when article text lacks explicit bucket/type keywords.
FEED_DEFAULTS: dict[str, tuple[list[str], list[str]]] = {
    "ETF Trends": (["ETF"], ["Vendor"]),
    "ETF.com": (["ETF"], ["Vendor"]),
    "ETF Strategy": (["ETF"], ["Vendor"]),
    "Nasdaq ETFs": (["ETF"], ["Vendor"]),
    "John Lothian News": (["Equity", "Options"], ["Broker-Dealer", "Market Maker"]),
    "Markets Media": (["Equity", "ETF"], ["Broker-Dealer", "Market Maker"]),
    "Finextra": (["Equity", "ETF"], ["Vendor", "Broker-Dealer"]),
    "Global Custodian": (["Equity", "ETF"], ["Broker-Dealer", "Vendor"]),
    "Global Trading": (["Equity", "Options"], ["Broker-Dealer", "Market Maker"]),
    "Finance Magnates": (["Equity", "Options", "ETF"], ["Broker-Dealer", "Retail"]),
    "Traders Magazine": (["Equity", "Options"], ["Broker-Dealer", "Market Maker"]),
    "MarketWatch": (["Equity", "ETF"], ["Broker-Dealer", "Retail"]),
    "TABB Forum": (["Equity", "Options"], ["Broker-Dealer", "Market Maker"]),
    "The TRADE": (["Equity", "ETF"], ["Broker-Dealer", "Market Maker"]),
    "Securities Finance Monitor": (["Equity", "ETF"], ["Broker-Dealer", "Market Maker"]),
    "Waters Technology": (["Equity", "Options", "ETF"], ["Vendor"]),
    "PR Newswire Financial": (["Equity", "ETF"], ["Vendor", "Broker-Dealer"]),
    "Hedgeweek": (["Equity", "ETF"], ["Broker-Dealer"]),
    "CoinDesk": (["Equity", "ETF"], ["Broker-Dealer", "Vendor"]),
    "Blockworks": (["Equity", "ETF"], ["Broker-Dealer", "Vendor"]),
    "Business Wire Financial": (["Equity", "ETF"], ["Vendor", "Broker-Dealer"]),
}


def _has_duplicate_token(name: str) -> bool:
    tokens = name.lower().split()
    return len(tokens) != len(set(tokens))


def _etf_fragment(name: str) -> bool:
    """Reject headline fragments ending in singular ETF (not issuer brands)."""
    lower = name.lower().strip()
    if not lower.endswith(" etf") and not lower.endswith(" etfs"):
        return False
    if lower.endswith(" etfs"):
        return False
    # Singular ETF — only allow short issuer-style names (e.g. "Roundhill ETF")
    tokens = lower.replace(" etf", "").split()
    if len(tokens) > 2:
        return True
    if any(t in HEADLINE_NOISE_WORDS or t in MONTH_TOKENS for t in tokens):
        return True
    return False


def _is_junk_name(name: str) -> bool:
    lower = name.lower().strip()
    if lower in JUNK_FIRM_PHRASES:
        return True
    if any(phrase in lower for phrase in JUNK_FIRM_PHRASES):
        return True
    if lower.endswith(" digest") or lower.startswith("daily "):
        return True
    if any(x in lower for x in (" staff ", " jln ", " introduces ", " launches ", " reshapes ")):
        return True
    if _has_duplicate_token(name):
        return True
    if _etf_fragment(name):
        return True

    tokens = lower.split()
    if tokens and tokens[0] in HEADLINE_NOISE_WORDS:
        return True
    noise_hits = sum(1 for t in tokens if t in HEADLINE_NOISE_WORDS or t in MONTH_TOKENS)
    if noise_hits >= 2:
        return True
    if len(tokens) >= 5 and not FIRM_SUFFIX_PATTERN.search(name):
        return True

    generic_etfs = {
        "etf", "etfs", "technology etf", "biotech etf", "active tech etf",
        "cash with this etf", "smid-cap etf", "mid-cap etf",
    }
    if lower in generic_etfs:
        return True
    if re.match(r"^[a-z]+ etf?s?$", lower):
        return True
    return False


def _extract_names_from_text(text: str) -> set[str]:
    names: set[str] = set()

    for pattern in (
        FIRM_SUFFIX_PATTERN,
        ETF_BRAND_PATTERN,
        ASSET_MGMT_PATTERN,
        CLEARING_EXEC_PATTERN,
    ):
        for match in pattern.findall(text):
            names.add(clean_firm_name(match))

    return names


def _is_valid_extracted_name(name: str, *, from_headline_verb: bool = False) -> bool:
    if not is_plausible_firm_name(name) or _is_junk_name(name):
        return False
    tokens = name.split()
    if from_headline_verb and len(tokens) == 1:
        token = tokens[0]
        return (
            len(token) >= 4
            and token[0].isupper()
            and token.lower() not in HEADLINE_NOISE_WORDS
        )
    return True


def extract_firm_names(title: str, description: str = "") -> list[str]:
    content = f"{title}\n{description}"
    names: set[str] = set()

    headline = content.strip().split("\n")[0][:200]
    verb_match = HEADLINE_VERB_PATTERN.match(headline)
    if verb_match:
        verb_name = clean_firm_name(verb_match.group(1))
        if _is_valid_extracted_name(verb_name, from_headline_verb=True):
            names.add(verb_name)

    for name in _extract_names_from_text(content):
        if _is_valid_extracted_name(name):
            names.add(name)

    return sorted(names)


def build_candidates_from_article(
    *,
    feed_name: str,
    link: str,
    title: str,
    description: str = "",
    max_names: int = 2,
) -> list[LeadCandidate]:
    content = f"{title} {description}"
    asset_buckets = classify_asset_buckets(content)
    firm_types = classify_firm_types(content)

    defaults = FEED_DEFAULTS.get(feed_name)
    if defaults:
        default_buckets, default_types = defaults
        if not asset_buckets:
            asset_buckets = list(default_buckets)
        if not firm_types:
            firm_types = list(default_types)

    if not asset_buckets or not firm_types:
        return []

    names = extract_firm_names(title, description)[:max_names]
    if not names:
        return []

    results: list[LeadCandidate] = []
    for name in names:
        candidate = LeadCandidate(
            firm_name=name,
            country_region=infer_country_region(content),
            asset_buckets=list(asset_buckets),
            firm_types=list(firm_types),
            summary=title[:200],
            recent_visibility=True,
            employee_count_estimated=True,
        )
        candidate.add_source(feed_name, link)
        results.append(candidate)
    return results
