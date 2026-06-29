"""Unit tests for dedupe logic (no Google credentials required)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.matching.dedupe import is_duplicate_firm, normalize_firm_name


def test_normalize_strips_suffixes():
    assert normalize_firm_name("Virtu Financial LLC") == normalize_firm_name("Virtu Financial")


def test_punctuation_insensitive():
    result = is_duplicate_firm("J.P. Morgan Securities", ["JP Morgan Securities"])
    assert result.is_duplicate


def test_fuzzy_match():
    result = is_duplicate_firm(
        "Susquehanna International Group",
        ["Susquehanna Intl Group"],
        threshold=80,
    )
    assert result.is_duplicate


def test_not_duplicate():
    result = is_duplicate_firm("MEMX", ["Jane Street"])
    assert not result.is_duplicate


if __name__ == "__main__":
    test_normalize_strips_suffixes()
    test_punctuation_insensitive()
    test_fuzzy_match()
    test_not_duplicate()
    print("All dedupe tests passed.")
