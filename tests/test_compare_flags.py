"""Pure helper for the dev-split tool comparison. No corpus reads."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from compare_flags import uncovered


def test_uncovered_drops_spans_clichefix_already_marked():
    extra = uncovered(
        ["tapestry", "We", "were calculated", "a tapestry of"],
        ["tapestry of sound"],
    )
    assert extra == ["were calculated"]


def test_uncovered_keeps_a_phrase_clichefix_missed():
    assert uncovered(["delve into"], ["landscape"]) == ["delve into"]
