"""Extract firm names and categories from LinkedIn feed content."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlparse

from src.sources.base import clean_firm_name
from src.utils.http import FIRM_SUFFIX_PATTERN, is_plausible_firm_name

LINKEDIN_COMPANY_RE = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/([a-zA-Z0-9\-_%]+)/?",
    re.I,
)

# Capital-markets firms often appear verbatim in Jim's feed.
KNOWN_INDUSTRY_FIRMS = {
    "webull", "webull financial", "cboe", "cboe global markets", "nasdaq", "dtcc",
    "imc", "imc trading", "tradeweb", "tradeweb markets", "blue ocean", "blue ocean ats",
    "clear street", "digital prime", "galaxy", "galaxy digital", "zerohash", "marex",
    "flextrade", "flextrade systems", "texas stock exchange", "txse", "sta",
    "security traders association", "monark", "box options", "memx", "occ",
    "citadel securities", "virtu", "optiver", "jane street", "flow traders",
    "interactive brokers", "tastytrade", "robinhood", "apex clearing", "pershing",
    "charles schwab", "fidelity", "goldman sachs", "jpmorgan", "bank of america",
    "bloomberg", "refinitiv", "ss&c", "broadridge", "marketaxess", "liquidnet",
}

CATEGORY_KEYWORDS = {
    "exchange": ("exchange", "cboe", "nasdaq", "nyse", "ats", "txse", "box options", "memx"),
    "broker": ("broker", "webull", "robinhood", "retail", "trading platform", "monark"),
    "infra": ("dtcc", "clearing", "custod", "prime", "settlement", "post-trade"),
    "digital assets": ("crypto", "bitcoin", "digital asset", "token", "blockchain", "zerohash", "galaxy"),
    "vendor": ("ems", "oms", "technology", "software", "flextrade", "vendor", "platform"),
}


def slug_to_firm_name(slug: str) -> str:
    decoded = unquote(slug).replace("-", " ").replace("_", " ")
    return clean_firm_name(decoded.title())


def extract_company_urls(text: str) -> list[str]:
    return LINKEDIN_COMPANY_RE.findall(text or "")


def extract_firms_from_post_text(
    text: str,
    *,
    known_sponsors: list[str] | None = None,
) -> list[tuple[str, str]]:
    """Return (firm_name, category) tuples extracted from post text."""
    if not text:
        return []

    found: dict[str, str] = {}
    lower = text.lower()

    # Explicit @-style or capitalized mentions from sponsor list
    for sponsor in known_sponsors or []:
        if sponsor.lower() in lower:
            found[sponsor] = infer_category(sponsor, text)

    # LinkedIn company link slugs
    for slug in extract_company_urls(text):
        name = slug_to_firm_name(slug)
        if is_plausible_firm_name(name):
            found[name] = infer_category(name, text)

    # Regex suffix patterns (e.g. "Clear Street", "Webull Financial")
    for match in FIRM_SUFFIX_PATTERN.findall(text):
        name = clean_firm_name(match)
        if is_plausible_firm_name(name):
            found[name] = infer_category(name, text)

    # Known industry tokens in feed copy
    for token in KNOWN_INDUSTRY_FIRMS:
        if token in lower:
            name = clean_firm_name(token.title())
            found[name] = infer_category(name, text)

    return sorted((n, c) for n, c in found.items())


def infer_category(firm_name: str, context: str = "") -> str:
    combined = f"{firm_name} {context}".lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(k in combined for k in keywords):
            return category
    return "capital markets"


def extract_author_company(headline: str) -> str:
    """Parse 'Title at Company' or 'Title @ Company' from LinkedIn headline."""
    if not headline:
        return ""
    for sep in (" at ", " @ ", " | "):
        if sep in headline:
            company = headline.split(sep, 1)[1].strip()
            company = re.split(r"\s*[·|]\s*", company)[0].strip()
            if len(company) >= 2:
                return clean_firm_name(company)
    return ""


def linkedin_company_url(slug: str) -> str:
    slug = slug.strip().strip("/")
    return f"https://www.linkedin.com/company/{slug}/"
