"""Sentence and paragraph length variance. Even rhythm is a weak tell; thresholds are tentative.

Evidence is D: Wikipedia and Pangram describe uniform paragraphs and monotone sentences
qualitatively, and Pangram calls perplexity/burstiness detectors unreliable. Treat as a nudge.
"""

from __future__ import annotations

from ..models import Signal
from ._text import cv, paragraphs, sentences, words

MIN_WORDS = 150


def detect(text: str) -> list[Signal]:
    out: list[Signal] = []
    if len(words(text)) < MIN_WORDS:
        return out
    sents = sentences(text)
    if len(sents) >= 8:
        value = cv([len(words(s)) for s in sents])
        for limit, weight in ((0.30, 1.0), (0.40, 0.5)):
            if value < limit:
                out.append(Signal(
                    id="rhy-sentence-length", category="structural", family="rhythm",
                    weight=weight, evidence="D", value=round(value, 3), threshold=limit,
                    explanation_en="Even sentence length: almost no very short or very long sentences."))
                break
    paras = paragraphs(text)
    if len(paras) >= 5:
        value = cv([len(words(p)) for p in paras])
        if value < 0.25:
            out.append(Signal(
                id="rhy-paragraph-length", category="structural", family="rhythm",
                weight=1.0, evidence="D", value=round(value, 3), threshold=0.25,
                explanation_en="Paragraphs of nearly equal length; human paragraph length varies more."))
    return out
