"""Pure helpers for eval/error_analysis.py. No corpus, no model."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))

from error_analysis import (
    candidates,
    counts,
    has_corrective_pivot,
    has_even_rhythm,
    has_hedge_stack,
    has_not_but,
    has_not_just,
    has_rhetorical_colon,
    has_scene_opener,
    has_staccato,
    has_stock_frame,
    is_flagged,
    marker_table,
    rate,
)


def test_counts_split_labels():
    assert counts(["human", "llm", "human", "other"]) == (2, 1)


def test_is_flagged_uses_fiction_cut():
    assert is_flagged(29, "fiction") is True
    assert is_flagged(28, "fiction") is False
    assert is_flagged(40, "general") is True
    assert is_flagged(39, "docs") is False
    assert is_flagged(14, "fiction") is False


def test_rate_rejects_empty():
    assert rate(1, 4) == 0.25
    with pytest.raises(ValueError):
        rate(0, 0)


def test_stock_frame_announce_and_closer():
    assert has_stock_frame("This study examined sleep in students over eight weeks.")
    assert has_stock_frame("This section walks you through the first install.")
    assert has_stock_frame("The bank today announced a new branch on the high street.")
    assert has_stock_frame("Now that you have saved the file, close the window.")
    assert has_stock_frame("Keywords: sleep, stress, students")
    assert not has_stock_frame("In this study, we present data on tests of sleep.")
    assert not has_stock_frame("The cat sat on the mat.")


def test_staccato_needs_eight_sentences_and_a_short_share():
    short = " ".join(["The cat sat down."] * 8)
    long = " ".join(["The cat sat on the old red mat by the door and waited there."] * 8)
    assert has_staccato(short) is True
    assert has_staccato(long) is False
    assert has_staccato(" ".join(["The cat sat down."] * 7)) is False


def test_rhetorical_colon_is_a_clause_not_a_clock():
    hit = "The relationship was non-linear: performance increased after seven hours and then stopped."
    clock = "The session will start at 10:00 and the team will meet in the main room afterwards."
    label = "Media contact: Sarah Whitlock will send the images on request tomorrow morning."
    assert has_rhetorical_colon(hit) is True
    assert has_rhetorical_colon(clock) is False
    assert has_rhetorical_colon(label) is False


def test_scene_opener_and_negation_variants():
    assert has_scene_opener("By November, the ferry ran only twice a week in bad weather.")
    assert not has_scene_opener("The boat left by November after the storm had passed.")
    assert has_not_but("She saw it was not a dog at all but a coat on the beach.")
    assert not has_not_but("It is not only fast but also cheap today.")
    assert has_not_just("He didn't care about the papers, just whether the part had arrived.")
    assert has_corrective_pivot("It doesn't really fall, it just flies sideways into your face.")
    assert not has_corrective_pivot("The cat sat on the mat.")


def test_hedge_stack_and_even_rhythm():
    hedges = "The effect may be real, but whether it could last is unknown to us."
    assert has_hedge_stack(hedges) is True
    assert has_hedge_stack("This may help the team finish the work.") is False
    even = " ".join(["One two three four."] * 8)
    lengths = ["Aa bb.", "The " + "word " * 18 + "end."] * 4
    assert has_even_rhythm(even) is True
    assert has_even_rhythm(" ".join(lengths)) is False


def test_candidates_rank_by_model_minus_human():
    rows = [("wide", 0.5, 0.25), ("colon", 0.0, 0.5), ("scene", 0.0, 0.25)]
    ranked = candidates(rows)
    assert [name for name, _gap in ranked] == ["colon", "scene"]
    assert ranked[0][1] == pytest.approx(0.5)
    assert ranked[1][1] == pytest.approx(0.25)


def test_marker_table_sums_positive_points():
    flagged = [{"a": 3.0, "b": 1.0, "c": -2.0}]
    clear = [{"a": 2.0}, {}]
    assert marker_table(flagged, clear) == [("a", 3.0, 1, 1), ("b", 1.0, 1, 0)]
