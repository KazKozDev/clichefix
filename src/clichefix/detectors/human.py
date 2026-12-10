"""Counter-signals: plain constructions that Wikipedia editors report as more human (grade C).

A text with many of them gets a negative signal that lowers the score. Observation is from
Wikipedia prose; it may not carry over to other genres.
"""

from __future__ import annotations

import re

from ..models import Signal
from ._text import words

MIN_WORDS = 150
HUMAN = re.compile(
    r"\b(?:very|perhaps|tends? to|in order to|the fact that|as a result of|all of the|a part of|"
    r"one of the best|is the only|was the first)\b", re.IGNORECASE)


def detect(text: str) -> list[Signal]:
    n = len(words(text))
    if n < MIN_WORDS:
        return []
    per_1k = len(HUMAN.findall(text)) / n * 1000
    if per_1k < 3:
        return []
    return [Signal(
        id="hum-plain-constructions", category="human", family="human-traits", weight=-1.0,
        evidence="C", value=round(per_1k, 2), threshold=3.0,
        explanation_en="Plain, categorical constructions (very, perhaps, in order to, the only...) "
                       "are more typical of human writing.")]
