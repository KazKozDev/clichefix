"""Grammar tell: comma-led present participial clauses (', ensuring ...', ', highlighting ...').

Reinhart et al. (PNAS 2025) found instruction-tuned models use present participial clauses 2-5x
more than people (human rate about 1.7 per 1000 tokens, table value unverified). This regex is
only a rough proxy for that count: it sees only comma-led clauses, so thresholds are tentative.
Nominalization and agentless-passive checks need a POS tagger and are not implemented.
"""

from __future__ import annotations

import re

from ..models import Signal
from ._text import words

MIN_WORDS = 200
PARTICIPLE = re.compile(r",\s+(?!including\b|according\b|following\b|regarding\b|during\b|being\b)"
                        r"[a-z]{3,}ing\b")


def detect(text: str) -> list[Signal]:
    n = len(words(text))
    if n < MIN_WORDS:
        return []
    per_1k = len(PARTICIPLE.findall(text)) / n * 1000
    for limit, weight in ((10, 2.0), (6, 1.0)):
        if per_1k >= limit:
            return [Signal(
                id="syn-participial-clauses", category="structural", family="syntax",
                weight=weight, evidence="A", value=round(per_1k, 2), threshold=limit,
                explanation_en="Many comma-led participial clauses; instruction-tuned models use them "
                               "2-5x more than people. Threshold is a rough proxy.")]
    return []
