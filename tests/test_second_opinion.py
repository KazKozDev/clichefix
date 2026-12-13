import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import second_opinion as so
from evallib import Doc


def test_cut_includes_no_more_than_budget_even_with_ties():
    h = [0., 1., 2., 2., 3.]
    cut = so.budget_cut(h, 2)
    assert (np.array(h) > cut).tolist() == [False, False, False, False, True]
    assert so.budget_cut(h, 0) == 3


def test_prompt_and_source_groups_stay_together():
    docs = [Doc(file=f"{i}-{j}", label=label, genre="docs", prompt_id=f"p{i}",
                source=f"source{i}") for label in ("llm", "human") for i in range(10)
            for j in range(2)]
    ids = so.fold_ids(docs)
    assert np.array_equal(ids[::2], ids[1::2])
    assert set(ids) == set(range(5))
    assert np.array_equal(ids, so.fold_ids(docs))


def test_feature_values_preserve_sign_and_existing_category_points():
    report = SimpleNamespace(category_scores={"structural": 2.5}, signals=[SimpleNamespace(id="rhythm")],
                             contributions={"rhythm": -1.5, "lex-item": 4, "det-span": 3})
    assert so.features(report, {"lex-item"}) == {"category/structural": 2.5, "rhythm": -1.5, "det-span": 3}


def test_l2_fit_has_finite_weights_and_ignores_constant_column():
    x = np.array([[-2., 1], [-1., 1], [1., 1], [2., 1]])
    y = np.array([0, 0, 1, 1])
    intercept, weights = so.fit(x, y)
    assert abs(intercept) < 1e-8
    assert 0 < weights[0] < 5
    assert weights[1] == 0


def test_percentile_cut_is_strict_and_lands_on_the_rank():
    human = np.arange(101, dtype=float)
    assert so.human_percentile(human, 94) == 94
    assert int((human > so.human_percentile(human, 94)).sum()) == 6
    assert so.human_percentile([1., 1., 1., 1.], 94) == 1.


def test_weight_stability_flags_a_sign_change_and_keeps_a_zero_column():
    rows = np.array([[1., -1., 0.], [1.2, 1., 0.], [0.8, -0.5, 0.]])
    same, ratio = so.weight_stability(rows)
    assert same.tolist() == [True, False, True]
    assert ratio[0] == (1.2 / 0.8)
    assert ratio[2] == 1
    assert ratio[1] == 2


def test_first_cut_within_budget_skips_rules_that_flag_too_many_humans():
    rows = [("budget", 12, 103), ("p94", 9, 90), ("nested", 6, 80), ("above all", None, None)]
    assert so.first_within_budget(rows) == ("nested", 6, 80)
    assert so.first_within_budget([("budget", 12, 1), ("p94", None, 4)]) is None


def test_identical_pairs_finds_equal_columns_only():
    names = ["a", "b", "c"]
    matrix = np.array([[1., 1., 2.], [3., 3., 4.]])
    assert so.identical_pairs(names, matrix) == ["a = b"]
