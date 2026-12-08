"""Company-name normalisation and matching against the target firm list."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Firm

_SUFFIXES = {
    "inc", "incorporated", "llc", "llp", "pllc", "pc", "pa", "ps", "corp", "corporation",
    "co", "company", "companies", "ltd", "limited", "group", "usa", "us", "na", "plc",
    "holdings", "the",
}


def normalize_company(name: str | None) -> str:
    """'Kimley-Horn and Associates, Inc.' -> 'kimley horn and associates'."""
    if not name:
        return ""
    s = name.lower().replace("&", " and ").replace("+", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    tokens = s.split()
    while tokens and tokens[-1] in _SUFFIXES:
        tokens.pop()
    while tokens and tokens[0] == "the":
        tokens.pop(0)
    return " ".join(tokens)


@dataclass(frozen=True)
class _Pattern:
    text: str
    firm_index: int
    first_word_only: bool


class FirmMatcher:
    """Finds which target firm (if any) a JobSpy company string belongs to."""

    def __init__(self, firms: list[Firm]):
        self.firms = firms
        patterns: list[_Pattern] = []
        for i, firm in enumerate(firms):
            seen = set()
            for raw in [firm.name, *firm.aliases]:
                text = normalize_company(raw)
                if not text or text in seen:
                    continue
                seen.add(text)
                patterns.append(_Pattern(text, i, first_word_only=len(text) <= 3))
        # Longest patterns first so "gannett fleming transystems" beats "gannett fleming".
        self._patterns = sorted(patterns, key=lambda p: -len(p.text))

    def match(self, company: str | None) -> Firm | None:
        norm = normalize_company(company)
        if not norm:
            return None
        padded = f" {norm} "
        for p in self._patterns:
            if p.first_word_only:
                if norm == p.text or norm.startswith(p.text + " "):
                    return self.firms[p.firm_index]
            elif f" {p.text} " in padded:
                return self.firms[p.firm_index]
        return None
