"""Plain-language verdict from the hand score, the logistic score and Binoculars.

The rates are the one dev count in docs/corpus-checks.md (252 texts). They are not
recomputed here, and the line is not proof of who wrote a text.
"""

from __future__ import annotations

from .logistic import THRESHOLD, logistic_flag, logistic_value
from .models import Report
from .scoring import noticeable_cut

# Cached dev Binoculars: a value at or under this flags. It keeps 7 of 119 humans.
BINOCULARS_FLAG_AT = 0.71

_TAIL = " This is not proof of who wrote it."
_MIX = (
    " These rates come from our test set, where humans and model texts are about half and half, "
    "so on real text with a different mix the error rate will differ."
)
_TUNED = (" Measured on the texts these scores were tuned on; "
          "on new texts expect more mistakes. On the public RAID slice the logistic score was near chance (AUC 0.52), so these error rates hold only for text like ours.")

# Count of flags that are up -> (title, why, humans, model texts, error clause).
# The error is humans/(humans+models) on a model-leaning level, and models/(humans+models)
# on "no clear signs". The range is a 95% Wilson interval, nearest percent. See corpus-checks.
_THREE = {
    3: ("Strong signs of model text",
        "the hand score, the logistic score and Binoculars all flag it",
        "0 of 119", "53 of 133",
        "wrong for about 0% of texts here (between 0% and 7%)"),
    2: ("Likely model text", "2 of the 3 flags are up", "0 of 119", "41 of 133",
        "wrong for about 0% of texts here (between 0% and 9%)"),
    1: ("Mixed, look at the highlights", "1 of the 3 flags is up", "15 of 119", "31 of 133",
        "wrong for about 33% of texts here (between 21% and 47%)"),
    0: ("No clear signs", "none of the 3 flags is up", "104 of 119", "8 of 133",
        "wrong for about 7% of texts here (between 4% and 13%)"),
}
_TWO = {
    2: ("Strong signs of model text",
        "the hand score and the logistic score both flag it",
        "0 of 119", "58 of 133",
        "wrong for about 0% of texts here (between 0% and 6%)"),
    1: ("Mixed, look at the highlights", "one of the two flags is up", "8 of 119", "49 of 133",
        "wrong for about 14% of texts here (between 7% and 25%)"),
    0: ("No clear signs", "neither flag is up", "111 of 119", "26 of 133",
        "wrong for about 19% of texts here (between 13% and 26%)"),
}


def hand_flagged(score: int, mode: str) -> bool:
    """The hand score flags at the mode cut (fiction 29, academic 44, otherwise 40)."""
    return score >= noticeable_cut(mode)


def binoculars_flagged(value: float) -> bool:
    return value <= BINOCULARS_FLAG_AT


def verdict_text(hand: bool, logistic: bool, binoculars: bool | None) -> str:
    """Three flags when Binoculars is present, otherwise the hand score and the logistic score."""
    if binoculars is None:
        title, why, humans, models, wrong = _TWO[int(hand) + int(logistic)]
    else:
        title, why, humans, models, wrong = _THREE[int(hand) + int(logistic) + int(binoculars)]
    rates = (f"On our 252 test texts, {humans} humans and {models} model texts land here, "
             f"{wrong}.")
    return f"{title}: {why}. {rates}" + _MIX + _TUNED + _TAIL


def verdict_for_report(report: Report) -> str | None:
    """The CLI and the HTML report show this only with --score logistic or --predictability."""
    logistic_score = report.logistic_score
    binoculars = report.predictability
    if logistic_score is None and binoculars is None:
        return None
    hand = hand_flagged(report.score, report.mode)
    if binoculars is not None:
        value = logistic_score if logistic_score is not None else logistic_value(report)
        return verdict_text(hand, logistic_flag(value, THRESHOLD), binoculars_flagged(binoculars))
    assert logistic_score is not None  # the early return covers both numbers missing
    return verdict_text(hand, logistic_flag(logistic_score, THRESHOLD), None)
