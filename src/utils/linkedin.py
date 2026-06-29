"""LinkedIn company URL resolution and validation."""

from __future__ import annotations

import logging
import re
import time
from urllib.parse import unquote, urlparse

import httpx
from rapidfuzz import fuzz

logger = logging.getLogger("sta_leads.linkedin")

_validation_cache: dict[str, bool] = {}

LEGAL_SUFFIXES = (
    "inc",
    "llc",
    "ltd",
    "limited",
    "plc",
    "corp",
    "corporation",
    "company",
    "co",
    "lp",
    "llp",
    "trust",
    "group",
    "holdings",
)

NOISE_TOKENS = (
    "investments",
    "investment",
    "management",
    "asset",
    "assets",
    "financial",
    "financials",
    "capital",
    "securities",
    "exchange",
    "global",
    "international",
    "services",
    "solutions",
    "partners",
    "advisors",
    "advisers",
    "etfs",
    "etf",
)

LINKEDIN_COMPANY_RE = re.compile(
    r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/([a-zA-Z0-9\-_%]+)/?",
    re.I,
)

UNAVAILABLE_MARKERS = (
    "page not found",
    "page isn't available",
    "no longer exists",
    "this linkedin page isn't available",
)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def normalize_linkedin_company_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    match = LINKEDIN_COMPANY_RE.search(url)
    if not match:
        return ""
    slug = unquote(match.group(1)).strip("/")
    if not slug or slug.lower() in {"company", "search"}:
        return ""
    return f"https://www.linkedin.com/company/{slug}/"


def _slugify(name: str, *, drop_noise: bool = False) -> str:
    value = name.lower().strip()
    value = value.replace("*", "")
    value = value.replace("&", " and ")
    value = re.sub(r"[^\w\s-]", "", value)
    value = re.sub(r"\s+", " ", value).strip()
    parts = value.split()
    filtered: list[str] = []
    for part in parts:
        if part in LEGAL_SUFFIXES:
            continue
        if drop_noise and part in NOISE_TOKENS:
            continue
        filtered.append(part)
    slug = "-".join(filtered)
    return re.sub(r"-+", "-", slug).strip("-")


def linkedin_slug_variants(firm_name: str) -> list[str]:
    """Generate plausible LinkedIn company slugs to probe."""
    seen: set[str] = set()
    variants: list[str] = []

    def add(slug: str) -> None:
        slug = slug.strip("-")
        if slug and slug not in seen and len(slug) >= 2:
            seen.add(slug)
            variants.append(slug)

    add(_slugify(firm_name))
    add(_slugify(firm_name, drop_noise=True))
    add(re.sub(r"[^a-z0-9]+", "", _slugify(firm_name)))
    add(re.sub(r"[^a-z0-9]+", "", _slugify(firm_name, drop_noise=True)))

    tokens = [t for t in _slugify(firm_name).split("-") if t]
    if len(tokens) >= 2:
        add(f"{tokens[0]}-{tokens[-1]}")
        add("".join(tokens))
        add("".join(tokens[:2]))

    # Brand-style: drop "exchange", keep distinctive token
    if "exchange" in firm_name.lower():
        add(_slugify(re.sub(r"\bexchange\b", "", firm_name, flags=re.I)))

    lower = firm_name.lower()
    if "london stock exchange" in lower or lower.strip() in {"lseg", "london stock exchange group"}:
        add("london-stock-exchange")
        add("lseg")
    if "apex clearing" in lower or "apex fintech" in lower:
        add("apex-fintech")
    if "e*trade" in lower or "etrade" in lower or "e trade" in lower:
        add("etrade")
    if "themes" in lower and "etf" in lower:
        add("themesetfs")

    return variants


def extract_linkedin_urls_from_html(html: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for match in LINKEDIN_COMPANY_RE.finditer(html or ""):
        normalized = normalize_linkedin_company_url(match.group(0))
        if normalized and normalized not in seen:
            seen.add(normalized)
            urls.append(normalized)
    return urls


def _page_title(html: str) -> str:
    match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I)
    return match.group(1).strip() if match else ""


def _normalize_match_text(value: str) -> str:
    value = value.lower().replace("*", "")
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _title_match_score(firm_name: str, page_title: str) -> float:
    if not firm_name or not page_title:
        return 0.0
    company = page_title.split("|")[0].strip()
    firm_norm = _normalize_match_text(firm_name)
    company_norm = _normalize_match_text(company)
    score = float(
        max(
            fuzz.token_sort_ratio(firm_norm, company_norm),
            fuzz.partial_ratio(firm_norm, company_norm) * 0.95,
        )
    )
    firm_tokens = firm_name.split()
    company_tokens = company.split()
    if len(firm_tokens) >= 2 and len(company_tokens) == 1:
        score -= 15.0
    return score


def _fetch_linkedin_page(client: httpx.Client, url: str) -> httpx.Response | None:
    normalized = normalize_linkedin_company_url(url)
    if not normalized:
        return None
    for attempt in range(3):
        try:
            response = client.get(normalized, headers=BROWSER_HEADERS, follow_redirects=True)
            if response.status_code in {429, 999}:
                time.sleep(1.5 * (attempt + 1))
                continue
            return response
        except Exception as exc:
            logger.debug("LinkedIn fetch failed for %s (attempt %d): %s", normalized, attempt + 1, exc)
            time.sleep(1.0)
    return None


def _score_linkedin_page(response: httpx.Response, *, firm_name: str) -> float:
    if response.status_code == 404:
        return 0.0

    html = response.text or ""
    lower = html.lower()
    if any(marker in lower for marker in UNAVAILABLE_MARKERS):
        return 0.0

    if "/company/" not in str(response.url).lower():
        return 0.0

    title = _page_title(html)
    if not title or title == "LinkedIn" or "| linkedin" not in title.lower():
        return 0.0

    if not firm_name:
        return 100.0

    return _title_match_score(firm_name, title)


def is_valid_linkedin_company_response(
    response: httpx.Response,
    *,
    firm_name: str = "",
    min_title_score: float = 72.0,
) -> bool:
    return _score_linkedin_page(response, firm_name=firm_name) >= min_title_score


def validate_linkedin_url(
    client: httpx.Client,
    url: str,
    *,
    firm_name: str = "",
    min_title_score: float = 72.0,
) -> bool:
    cache_key = f"{normalize_linkedin_company_url(url)}|{firm_name}|{min_title_score}"
    if cache_key in _validation_cache:
        return _validation_cache[cache_key]

    response = _fetch_linkedin_page(client, url)
    result = bool(response and _score_linkedin_page(response, firm_name=firm_name) >= min_title_score)
    _validation_cache[cache_key] = result
    return result


def _best_linkedin_match(
    client: httpx.Client,
    firm_name: str,
    urls: list[str],
    *,
    min_title_score: float = 72.0,
) -> str:
    best_url = ""
    best_score = 0.0

    for url in urls:
        response = _fetch_linkedin_page(client, url)
        if not response:
            continue
        score = _score_linkedin_page(response, firm_name=firm_name)
        if score >= min_title_score and score > best_score:
            best_score = score
            best_url = normalize_linkedin_company_url(str(response.url))
        time.sleep(0.3)

    return best_url


def resolve_linkedin_url(
    client: httpx.Client,
    firm_name: str,
    *,
    website_html: str = "",
    existing_url: str = "",
    max_probes: int = 8,
) -> str:
    """
    Return a verified LinkedIn company URL, or empty string if none found.
    Probes website links and slug variants, then picks the best title match.
    """
    candidates: list[str] = []

    if existing_url:
        normalized = normalize_linkedin_company_url(existing_url)
        if normalized:
            candidates.append(normalized)

    for url in extract_linkedin_urls_from_html(website_html):
        candidates.append(url)

    for slug in linkedin_slug_variants(firm_name)[:max_probes]:
        candidates.append(f"https://www.linkedin.com/company/{slug}/")

    deduped: list[str] = []
    seen: set[str] = set()
    for url in candidates:
        normalized = normalize_linkedin_company_url(url)
        if normalized and normalized not in seen:
            seen.add(normalized)
            deduped.append(normalized)

    best = _best_linkedin_match(client, firm_name, deduped, min_title_score=72.0)
    if not best:
        best = _best_linkedin_match(client, firm_name, deduped, min_title_score=65.0)
    if not best:
        best = _best_linkedin_match(client, firm_name, deduped, min_title_score=60.0)

    if best:
        logger.debug("LinkedIn resolved for %s: %s", firm_name, best)
    else:
        logger.info("No verified LinkedIn URL for %s", firm_name)
    return best


def guess_linkedin_url(firm_name: str) -> str:
    """Deprecated: returns unverified guess. Use resolve_linkedin_url instead."""
    slug = _slugify(firm_name)
    if not slug:
        return ""
    return f"https://www.linkedin.com/company/{slug}/"
