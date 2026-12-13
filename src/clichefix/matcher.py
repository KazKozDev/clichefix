"""Find dictionary markers in text. Word forms: 'delve' also matches delves/delved/delving."""

from __future__ import annotations

import re

from .context import phrase_spans
from .models import Marker, Match

# Longest alternative first. -er/-est sit with the other optional endings.
_SUFFIXES = r"(?:ing|est|er|es|ed|ly|s|d)?"
_Y_TAILS = r"(?:iest|ier|ying|ies|ied|ily|y)"
# weave -> wove/woven is the one irregular these endings cannot build.
_IRREGULAR: dict[str, tuple[str, ...]] = {"weave": ("woven", "wove")}


def _phrase_body(pattern: str) -> str:
    """Literal phrase, with any whitespace run allowed between words. The text itself is not rewritten."""
    words = pattern.split()
    if len(words) < 2:
        return re.escape(pattern)
    return r"\s+".join(re.escape(w) for w in words)


def _word_body(pattern: str) -> str:
    """One token: plural, -s, -ed, -ing, -ly, -er/-est. A word in -y also takes -ier/-iest/-ily."""
    escaped = re.escape(pattern)
    if pattern.endswith("y"):  # tapestry -> tapestries; noteworthy -> noteworthier, noteworthily
        body = f"{escaped[:-1]}{_Y_TAILS}{_SUFFIXES}"
    else:
        stem = escaped[:-1] if pattern.endswith("e") else escaped
        if re.search(r"[aeiou]l$", pattern):  # unravel -> unravelled
            body = f"{stem}l?e?{_SUFFIXES}"
        else:
            body = f"{stem}e?{_SUFFIXES}"
    extra = _IRREGULAR.get(pattern.lower())
    if extra:
        body = "(?:" + body + "|" + "|".join(re.escape(form) for form in extra) + ")"
    return body


def _regex_for(marker: Marker) -> re.Pattern[str]:
    if marker.kind == "regex":
        return re.compile(marker.pattern, re.IGNORECASE | re.MULTILINE)
    # A one-token phrase (game-changer) inflects. A multi-word phrase stays literal.
    if marker.kind == "word" or len(marker.pattern.split()) == 1:
        return re.compile(rf"\b{_word_body(marker.pattern)}\b", re.IGNORECASE)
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
