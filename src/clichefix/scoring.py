"""Turn matches and signals into a 0..100 score. Formula is documented in docs/scoring.md."""

from __future__ import annotations

import math
from collections import defaultdict

from .models import Match, Signal

SATURATION = 35.0  # weighted hits per 1000 words at which the score is ~63 (was 25; fitted 2026-12-10, only moves the FPR/TPR trade-off, not the AUC)
MIN_WORDS = 500  # density is computed over at least this many words (short-text guard)
SIGNAL_UNIT = 3.0  # density added per weight point of a whole-text signal
DIVERSITY_STEP = 0.1  # score bonus per extra category with a positive contribution
REPEAT_FREE = 2  # a marker may appear this many times at full weight
REPEAT_STEP = 0.15  # each further occurrence of the same marker weighs this much more...
SHORT_TEXT_WORDS = 150  # below this the score (and the whole-text signals) are unreliable
REPEAT_CAP = 2.0  # ...up to this multiple of its weight (tentative; to be fitted on the corpus)


NOTICEABLE_AT = 40  # score from which a text counts as flagged ("noticeable" or worse)
FICTION_NOTICEABLE_AT = 29  # fiction flags earlier (measured 2026-12-13; see docs/corpus-checks.md)


def noticeable_cut(mode: str) -> int:
    """Fiction flags from 29, academic from the cut in modes.yaml, everything else from 40."""
    if mode == "fiction":
        return FICTION_NOTICEABLE_AT
    from .modes import load_modes  # local: modes reads package data and does not import scoring

    cut = (load_modes().get(mode) or {}).get("cut")
    if isinstance(cut, bool) or not isinstance(cut, (int, float)):
        return NOTICEABLE_AT
    return int(cut)


def label_for(score: int, mode: str = "general") -> str:
    if score < 15:
        return "clean"
    if score < noticeable_cut(mode):
        return "light"
    if score < 70:
        return "noticeable"
    return "strong"


def repeat_multiplier(occurrence: int) -> float:
    """Weight multiplier for the n-th (1-based) hit of the same marker in one text.

    Different clichés are common in human writing; the same device used again and again is
    a template. Whole-text detectors (`det-*`) already measure repetition, so they are exempt.
    """
    return min(1 + REPEAT_STEP * max(occurrence - REPEAT_FREE, 0), REPEAT_CAP)


def _accumulate(matches: list[Match], words: int,
                signals: list[Signal] | None) -> tuple[dict[str, float], dict[str, float]]:
    """Weighted density per category and per marker/signal id (repeat penalty and short-text scaling applied)."""
    scale = 1000 / max(words, MIN_WORDS)
    per_category: dict[str, float] = defaultdict(float)
    per_source: dict[str, float] = defaultdict(float)
    seen: dict[str, int] = defaultdict(int)
    for m in sorted(matches, key=lambda x: x.start):
        seen[m.marker_id] += 1
        mult = 1.0 if m.marker_id.startswith("det-") else repeat_multiplier(seen[m.marker_id])
        value = m.weight * mult * scale
        per_category[m.category] += value
        per_source[m.marker_id] += value
    for s in signals or []:
        per_category[s.category] += s.weight * SIGNAL_UNIT
        per_source[s.id] += s.weight * SIGNAL_UNIT
    return per_category, per_source


def contributions(matches: list[Match], words: int, signals: list[Signal] | None = None) -> dict[str, float]:
    """What each marker or whole-text signal adds to the density, biggest first (negative = counter-signal)."""
    if words == 0:
        return {}
    _, per_source = _accumulate(matches, words, signals)
    ranked = sorted(per_source.items(), key=lambda kv: -abs(kv[1]))
    return {k: round(v, 2) for k, v in ranked if round(v, 2) != 0}


def score_matches(matches: list[Match], words: int,
                  signals: list[Signal] | None = None) -> tuple[int, dict[str, float], float]:
    if words == 0:
        return 0, {}, 0.0
    per_category, _ = _accumulate(matches, words, signals)
    positive = {c: v for c, v in per_category.items() if v > 0}
    total = sum(per_category.values())  # counter-signals (negative) reduce the total
    density = max(total, 0.0)
    diversity_bonus = 1 + DIVERSITY_STEP * max(len(positive) - 1, 0)
    score = round(100 * (1 - math.exp(-density * diversity_bonus / SATURATION)))
    cat_scores = {c: round(v, 2) for c, v in per_category.items()}
    return score, cat_scores, round(density, 2)
