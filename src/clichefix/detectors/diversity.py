"""Vocabulary richness: models reuse words less than people do.

Measured as MATTR-100 (moving-average type-token ratio over 100-word windows, step 10), which does not
depend on text length the way a plain type-token ratio does. On the eval corpus (dev: 87 human, 133 model
texts) the mean was 0.684 for humans and 0.773 for models, AUC 0.90, in every genre and for all five
models (claude, gpt, grok, gemini, deepseek); on the holdout split AUC was 0.83. The direction is the
opposite of what was first assumed (a poorer vocabulary): people repeat themselves, models vary words.

Evidence is D by the dictionary's scale (our own corpus only, no published threshold). Weak spots: on dev,
39% of human texts of 250-400 words reach 0.72 (6% at 400-700, only 3 texts above 700), so short polished prose
is a false-positive risk; texts under 150 words are skipped. The thresholds were chosen on dev, and the holdout
split was looked at while the signal was being designed, so its numbers are no longer an independent check.
"""

from __future__ import annotations

import re

from ..models import Signal

MIN_WORDS = 150
WINDOW = 100
STEP = 10
# (MATTR at or above, weight): the human 75th / 90th / 95th percentiles on dev were about 0.72 / 0.745 / 0.756.
BANDS: tuple[tuple[float, float], ...] = ((0.76, 3.0), (0.735, 2.0), (0.72, 1.0))
_WORD = re.compile(r"[a-z']+")


def mattr(text: str) -> float | None:
    """Moving-average type-token ratio, or None when the text is shorter than window + 20 words."""
    ws = _WORD.findall(text.lower())
    if len(ws) < max(MIN_WORDS, WINDOW + 20):
        return None
    starts = range(0, len(ws) - WINDOW + 1, STEP)
    return sum(len(set(ws[i:i + WINDOW])) / WINDOW for i in starts) / len(starts)


def detect(text: str) -> list[Signal]:
    value = mattr(text)
    if value is None:
        return []
    for limit, weight in BANDS:
        if value >= limit:
            return [Signal(
                id="div-rich-vocabulary", category="structural", family="diversity",
                weight=weight, evidence="D", value=round(value, 3), threshold=limit,
                explanation_en="Very varied vocabulary: words are rarely reused, as in model text "
                               "(people repeat themselves more).")]
    return []
