"""Conservative firm-name deduplication and overlap detection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from rapidfuzz import fuzz

LEGAL_SUFFIXES = (
    "incorporated",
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
    "plc",
    "ag",
    "sa",
    "gmbh",
    "bv",
    "nv",
)

NOISE_TOKENS = (
    "group",
    "holdings",
    "securities",
    "capital",
    "financial",
    "markets",
    "technologies",
    "systems",
    "partners",
    "advisors",
    "advisers",
    "management",
    "exchange",
    "brokerage",
    "investments",
    "international",
    "global",
    "usa",
    "us",
)

PUNCTUATION_RE = re.compile(r"[^\w\s&]")
WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class DedupeResult:
    is_duplicate: bool
    matched_name: str | None = None
    match_type: str | None = None
    score: float = 0.0


def strip_parenthetical(name: str) -> str:
    return re.sub(r"\([^)]*\)", "", name).strip()


def normalize_firm_name(name: str, *, strip_noise: bool = False) -> str:
    if not name:
        return ""

    value = name.strip().lower()
    value = strip_parenthetical(value)
    value = value.replace("&", " and ")
    value = PUNCTUATION_RE.sub(" ", value)
    value = WHITESPACE_RE.sub(" ", value).strip()

    tokens = value.split()
    filtered: list[str] = []
    for token in tokens:
        if token in LEGAL_SUFFIXES:
            continue
        if strip_noise and token in NOISE_TOKENS:
            continue
        filtered.append(token)

    return " ".join(filtered).strip()


def normalize_variants(name: str) -> set[str]:
    base = normalize_firm_name(name)
    stripped = normalize_firm_name(name, strip_noise=True)
    variants = {base, stripped}
    if base:
        variants.add(base.replace(" and ", " "))
    if stripped:
        variants.add(stripped.replace(" and ", " "))
    return {v for v in variants if v}


def _exact_or_variant_match(candidate: str, existing: str) -> DedupeResult | None:
    candidate_variants = normalize_variants(candidate)
    existing_variants = normalize_variants(existing)

    if candidate_variants & existing_variants:
        return DedupeResult(
            is_duplicate=True,
            matched_name=existing,
            match_type="normalized_exact",
            score=100.0,
        )
    return None


def _punctuation_insensitive_match(candidate: str, existing: str) -> DedupeResult | None:
    c = re.sub(r"[\W_]+", "", candidate.lower())
    e = re.sub(r"[\W_]+", "", existing.lower())
    if c and c == e:
        return DedupeResult(
            is_duplicate=True,
            matched_name=existing,
            match_type="punctuation_insensitive",
            score=100.0,
        )
    return None


def _suffix_insensitive_match(candidate: str, existing: str) -> DedupeResult | None:
    c = normalize_firm_name(candidate, strip_noise=True)
    e = normalize_firm_name(existing, strip_noise=True)
    if not c or not e:
        return None

    shorter, longer = (c, e) if len(c) <= len(e) else (e, c)
    if len(shorter) >= 4 and longer.startswith(shorter):
        return DedupeResult(
            is_duplicate=True,
            matched_name=existing,
            match_type="suffix_insensitive",
            score=95.0,
        )
    return None


def _parent_brand_heuristic(candidate: str, existing: str) -> DedupeResult | None:
    c_tokens = set(normalize_firm_name(candidate, strip_noise=True).split())
    e_tokens = set(normalize_firm_name(existing, strip_noise=True).split())
    if not c_tokens or not e_tokens:
        return None

    overlap = c_tokens & e_tokens
    if not overlap:
        return None

    # Shared distinctive token(s) with one side being a subset suggests same group.
    distinctive = {t for t in overlap if t not in NOISE_TOKENS and len(t) >= 4}
    if not distinctive:
        return None

    if c_tokens.issubset(e_tokens) or e_tokens.issubset(c_tokens):
        return DedupeResult(
            is_duplicate=True,
            matched_name=existing,
            match_type="parent_brand_heuristic",
            score=92.0,
        )
    return None


def _fuzzy_match(candidate: str, existing: str, threshold: int) -> DedupeResult | None:
    c = normalize_firm_name(candidate)
    e = normalize_firm_name(existing)
    if not c or not e:
        return None

    score = max(
        fuzz.ratio(c, e),
        fuzz.token_sort_ratio(c, e),
        fuzz.token_set_ratio(c, e),
    )
    if score >= threshold:
        return DedupeResult(
            is_duplicate=True,
            matched_name=existing,
            match_type="fuzzy",
            score=float(score),
        )
    return None


def is_duplicate_firm(
    candidate: str,
    existing_names: Iterable[str],
    *,
    threshold: int = 85,
) -> DedupeResult:
    candidate_clean = candidate.strip()
    if not candidate_clean:
        return DedupeResult(is_duplicate=False)

    for existing in existing_names:
        existing_clean = (existing or "").strip()
        if not existing_clean:
            continue

        if candidate_clean.lower() == existing_clean.lower():
            return DedupeResult(
                is_duplicate=True,
                matched_name=existing_clean,
                match_type="raw_exact",
                score=100.0,
            )

        for matcher in (
            _exact_or_variant_match,
            _punctuation_insensitive_match,
            _suffix_insensitive_match,
            _parent_brand_heuristic,
        ):
            result = matcher(candidate_clean, existing_clean)
            if result:
                return result

        fuzzy = _fuzzy_match(candidate_clean, existing_clean, threshold)
        if fuzzy:
            return fuzzy

    return DedupeResult(is_duplicate=False)


def find_related_entity(
    candidate: str,
    existing_names: Iterable[str],
    *,
    threshold: int = 75,
) -> DedupeResult | None:
    """Detect related-but-distinct entities (lower threshold, parent-brand overlap)."""
    for existing in existing_names:
        existing_clean = (existing or "").strip()
        if not existing_clean:
            continue

        parent = _parent_brand_heuristic(candidate, existing_clean)
        if parent:
            return parent

        fuzzy = _fuzzy_match(candidate, existing_clean, threshold)
        if fuzzy and fuzzy.score >= threshold:
            return DedupeResult(
                is_duplicate=False,
                matched_name=existing_clean,
                match_type="related_entity",
                score=fuzzy.score,
            )
    return None


def build_exclusion_set(names: Iterable[str]) -> list[str]:
    return sorted({(n or "").strip() for n in names if (n or "").strip()}, key=str.lower)
