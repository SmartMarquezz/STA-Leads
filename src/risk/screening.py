"""Risk screening for sanctions and scandal disqualification."""

from __future__ import annotations

import re
from dataclasses import dataclass

SCANDAL_PATTERNS = [
    re.compile(r"\b(fraud|ponzi|embezzlement|insider trading scandal)\b", re.I),
    re.compile(r"\b(charged with|indicted for|convicted of)\b.{0,60}\b(fraud|bribery|money laundering)\b", re.I),
    re.compile(r"\b(sec enforcement|doj investigation)\b.{0,80}\b(fraud|misconduct)\b", re.I),
]

SANCTIONS_KEYWORDS = [
    "ofac sanctioned",
    "sdn list",
    "specially designated national",
    "sanctions list",
    "blocked person",
]

NEGATIVE_CONTEXT_KEYWORDS = [
    "settlement with sec",
    "regulatory fine",
    "consent order",
    "civil penalty",
    "misleading investors",
]


@dataclass(frozen=True)
class RiskScreenResult:
    disqualified: bool
    flags: list[str]
    notes: list[str]


def screen_firm_risk(
    firm_name: str,
    *,
    search_snippets: list[str] | None = None,
    extra_text: str = "",
) -> RiskScreenResult:
    flags: list[str] = []
    notes: list[str] = []
    corpus = " ".join([firm_name, extra_text, *(search_snippets or [])]).lower()

    for keyword in SANCTIONS_KEYWORDS:
        if keyword in corpus:
            flags.append(f"sanctions_indicator:{keyword}")
            return RiskScreenResult(disqualified=True, flags=flags, notes=notes)

    for pattern in SCANDAL_PATTERNS:
        if pattern.search(corpus):
            flags.append("major_scandal_indicator")
            return RiskScreenResult(disqualified=True, flags=flags, notes=notes)

    for keyword in NEGATIVE_CONTEXT_KEYWORDS:
        if keyword in corpus:
            notes.append(f"Negative context noted: {keyword}")

    return RiskScreenResult(disqualified=False, flags=flags, notes=notes)
