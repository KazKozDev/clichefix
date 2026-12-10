"""Repetition: the same device used many times, and repeated 5-word phrases (grade D)."""

from __future__ import annotations

import re
from collections import Counter

from ..models import Signal
from ._text import words

MIN_WORDS = 200
DEVICE = re.compile(
    r"\bnot (?:just|only|merely)\b|\b(?:isn't|is not|wasn't) (?:just )?about\b|\bit(?:'s| is) not\b",
    re.IGNORECASE)
_STOP = frozenset(["a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "i", "you", "he", "she", "we", "they", "my", "your", "his", "her", "our", "their", "not", "no", "so", "if", "then", "than", "there", "here", "have", "has", "had", "do", "does", "did", "can", "could", "will", "would", "should", "may", "might"])


def detect(text: str) -> list[Signal]:
    out: list[Signal] = []
    count = len(DEVICE.findall(text))
    if count >= 3:
        out.append(Signal(
            id="rep-negative-parallelism", category="structural", family="negative-parallelism",
            weight=2.0, evidence="D", value=float(count), threshold=3.0,
            explanation_en="The 'not X but Y' device repeated several times in one text."))
    toks = [w.lower() for w in words(text)]
    if len(toks) >= MIN_WORDS:
        grams = Counter(tuple(toks[i:i + 5]) for i in range(len(toks) - 4))
        repeated = [g for g, c in grams.items() if c >= 3 and sum(t not in _STOP for t in g) >= 4]
        if len(repeated) >= 3:
            out.append(Signal(
                id="rep-phrases", category="structural", family="repetition", weight=2.0,
                evidence="D", value=float(len(repeated)), threshold=3.0,
                explanation_en="The same five-word phrases recur three or more times."))
    return out
