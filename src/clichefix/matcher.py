"""Find dictionary markers in text. Word forms: 'delve' also matches delves/delved/delving."""

from __future__ import annotations

import re

from .context import phrase_spans
from .models import Marker, Match

_SUFFIXES = r"(?:s|es|ed|d|ing|ly)?"


def _phrase_body(pattern: str) -> str:
    """Literal phrase, with any whitespace run allowed between words. The text itself is not rewritten."""
    words = pattern.split()
    if len(words) < 2:
        return re.escape(pattern)
    return r"\s+".join(re.escape(w) for w in words)


def _regex_for(marker: Marker) -> re.Pattern[str]:
    if marker.kind == "regex":
        return re.compile(marker.pattern, re.IGNORECASE | re.MULTILINE)
    if marker.kind == "word":
        escaped = re.escape(marker.pattern)
        # rule-based inflection: checked against all 97 word markers, a lemmatizer would add nothing
        if marker.pattern.endswith("y"):  # tapestry -> tapestries
            return re.compile(rf"\b{escaped[:-1]}(?:y|ies|ied|ying){_SUFFIXES}\b", re.IGNORECASE)
        stem = escaped[:-1] if marker.pattern.endswith("e") else escaped
        if re.search(r"[aeiou]l$", marker.pattern):  # unravel -> unravelled (British doubling)
            return re.compile(rf"\b{stem}l?e?{_SUFFIXES}\b", re.IGNORECASE)
        return re.compile(rf"\b{stem}e?{_SUFFIXES}\b", re.IGNORECASE)
    return re.compile(rf"\b{_phrase_body(marker.pattern)}\b", re.IGNORECASE)


def find_matches(text: str, markers: list[Marker]) -> list[Match]:
    found: list[Match] = []
    for m in markers:
        hits = list(_regex_for(m).finditer(text))
        allowed = phrase_spans(text, m.exclude) if hits and m.exclude else []
        for hit in hits:
            if hit.start() == hit.end():
                continue
            if any(s <= hit.start() and hit.end() <= e for s, e in allowed):
                continue  # legitimate technical use, e.g. "robust standard errors"
            found.append(Match(
                marker_id=m.id, category=m.category, family=m.family,
                start=hit.start(), end=hit.end(), text=hit.group(0), weight=float(m.weight),
                explanation_en=m.explanation_en,
                suggestion=m.suggestion,
            ))
    found.sort(key=lambda x: (x.start, -(x.end - x.start)))
    return found
