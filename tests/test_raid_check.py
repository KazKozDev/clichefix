"""RAID check (TODO 11.3): the threshold at 5% false positives and the per-model, per-attack table. No data download."""

import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import evallib
import raid_check

pd = pytest.importorskip("pandas")


def fake_scores(texts):
    """A stand-in for clichefix: texts that contain 'delve' score 90, the others 10."""
    return [90.0 if "delve" in t else 10.0 for t in texts]


def make_frame():
    rows = []
    for i in range(40):  # human texts, one in forty looks like a model text
        rows.append({"model": "human", "attack": "none", "text": "delve here" if i == 0 else f"plain human text {i}"})
    for model in ("gpt2", "mistral"):
        for i in range(10):
            rows.append({"model": model, "attack": "none", "text": "we delve into it" if i < 8 else "plain model text"})
    for i in range(10):
        rows.append({"model": "gpt2", "attack": "homoglyph", "text": "we dеlve into it"})  # the attack hides 'delve'
        rows.append({"model": "human", "attack": "homoglyph", "text": f"plain human text {i}"})
    return pd.DataFrame(rows)


def test_caught_at_counts_texts_strictly_above_the_human_cut():
    human = [float(s) for s in range(1, 21)]  # 5% of 20 is one text: the cut is the second highest, 19

    assert evallib.caught_at(human, [20.0, 19.0, 5.0], 0.05) == pytest.approx(1 / 3)


def test_caught_at_with_all_human_scores_tied_catches_only_higher_ones():
    assert evallib.caught_at([10.0] * 20, [10.0, 11.0], 0.05) == 0.5


def test_select_rows_is_deterministic_and_bounded():
    df = make_frame()

    first = raid_check.select_rows(df, 5, seed=1, model="gpt2", attack="none")
    again = raid_check.select_rows(df, 5, seed=1, model="gpt2", attack="none")

    assert len(first) == 5
    assert list(first.index) == list(again.index)
    assert set(first["model"]) == {"gpt2"} and set(first["attack"]) == {"none"}


def test_select_rows_returns_all_when_fewer_than_asked():
    assert len(raid_check.select_rows(make_frame(), 99, seed=1, model="mistral", attack="none")) == 10


def test_run_sets_the_cut_on_clean_human_texts_and_reports_each_model():
    result = raid_check.run(make_frame(), fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)

    assert result.cut == 10.0  # 1 of 40 human texts scores 90 (2.5%), so the 5% cut sits at the plain level
    assert result.by_model["gpt2"].rate == pytest.approx(0.8)
    assert result.by_model["mistral"].n == 10


def test_run_shows_an_attack_that_hides_the_marker():
    result = raid_check.run(make_frame(), fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)

    attack = result.by_attack["homoglyph"]
    assert attack.machine_rate == 0.0 and attack.human_rate == 0.0
    assert attack.machine_n == 10 and attack.human_n == 10


def test_run_needs_clean_human_texts():
    df = make_frame()
    df = df[df["model"] != "human"]

    with pytest.raises(ValueError, match="human"):
        raid_check.run(df, fake_scores, fpr=0.05, per_model=10, per_attack=10, seed=1)
