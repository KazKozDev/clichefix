"""Concreteness: share of numbers and mid-sentence capitalised names (grade D, tentative)."""

from __future__ import annotations

import re

from ..models import Signal
from ._text import sentences, words

MIN_WORDS = 200
THRESHOLD = 0.015  # concrete tokens per word


def detect(text: str) -> list[Signal]:
    n = len(words(text))
    if n < MIN_WORDS:
        return []
    concrete = len(re.findall(r"\b\d[\d.,]*\b", text))
    for sent in sentences(text):
        concrete += sum(1 for w in sent.split()[1:] if re.match(r"[A-Z][a-z]{2,}", w) and w != "I")
    value = concrete / n
    if value >= THRESHOLD:
        return []
    return [Signal(
        id="spe-low-concreteness", category="tonal", family="vagueness", weight=1.0,
        evidence="D", value=round(value, 4), threshold=THRESHOLD,
        explanation_en="Almost no numbers, names or concrete titles: generalities instead of facts.")]
