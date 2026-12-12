"""Learner check (TODO 11.4): are texts by non-native writers flagged more often than native ones?"""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import learner_check


def rows():
    out = []
    for i in range(1, 21):  # 20 native human texts, values 1..20, ten of them social
        out.append({"label": "human", "writer": "native", "genre": "social" if i <= 10 else "docs", "x": str(float(i))})
    out += [{"label": "human", "writer": "learner", "genre": "social", "x": v} for v in ("30", "25", "2", "1")]
    out.append({"label": "llm", "writer": "", "genre": "social", "x": "99"})  # model texts are ignored
    return out


def test_learners_are_counted_above_the_cut_set_on_native_texts():
    # 5% of 20 native texts is one text: the cut is the second highest, 19; two learners (30, 25) are above it
    row = learner_check.learner_table(rows(), {"x": 1}, fpr=0.05)["x"]

    assert row.cut == 19.0
    assert row.learner_n == 4
    assert row.learner_rate == 0.5
    assert row.native_social_rate == 0.0


def test_means_are_given_for_each_group():
    row = learner_check.learner_table(rows(), {"x": 1}, fpr=0.05)["x"]

    assert row.learner_mean == pytest.approx(14.5)
    assert row.native_social_mean == pytest.approx(5.5)
    assert row.native_mean == pytest.approx(10.5)


def test_low_values_count_as_model_like_when_the_sign_is_negative():
    row = learner_check.learner_table(rows(), {"x": -1}, fpr=0.05)["x"]

    assert row.cut == -2.0  # the second highest of -value among native texts
    assert row.learner_rate == 0.25  # only the learner with 1 is below the native range


def test_no_learner_texts_is_an_error():
    only_native = [r for r in rows() if r["writer"] != "learner"]

    with pytest.raises(ValueError, match="learner"):
        learner_check.learner_table(only_native, {"x": 1}, fpr=0.05)
