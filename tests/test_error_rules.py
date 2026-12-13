"""Pure helpers for eval/error_rules.py. No corpus reads."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import error_rules as rules


def test_assign_folds_is_stratified_and_stable():
    labels = ["human"] * 10 + ["llm"] * 10
    folds = rules.assign_folds(labels, 5, seed=0)
    assert folds == rules.assign_folds(labels, 5, seed=0)
    assert set(folds) == {0, 1, 2, 3, 4}
    for fold in range(5):
        got = [labels[i] for i, f in enumerate(folds) if f == fold]
        assert got.count("human") == 2
        assert got.count("llm") == 2


def test_batch_worthy_bar_is_auc_or_models_and_human_cap():
    base = rules.Trial(0.5, 7, 68)
    assert rules.batch_worthy(base, rules.Trial(0.5 + rules.AUC_GAIN, 8, 68)) is True
    assert rules.batch_worthy(base, rules.Trial(0.5 + 0.004, 7, 70)) is False
    assert rules.batch_worthy(base, rules.Trial(0.5 + 0.004, 8, 71)) is True
    assert rules.batch_worthy(base, rules.Trial(0.6, 9, 80)) is False


def test_pick_weight_respects_the_human_cap_then_auc_then_lighter():
    base = rules.Trial(0.5, 5, 10)
    scored = [
        ((1, 0), rules.Trial(0.55, 6, 11)),
        ((2, 0), rules.Trial(0.60, 6, 12)),
        ((3, 0), rules.Trial(0.70, 8, 20)),
    ]
    assert rules.pick_weight(scored, base) == (2, 0)
    tied = [
        ((1, 0), rules.Trial(0.60, 5, 13)),
        ((2, 0), rules.Trial(0.60, 5, 13)),
        ((3, 0), rules.Trial(0.60, 5, 13)),
    ]
    assert rules.pick_weight(tied, base) == (1, 0)
    over = [
        ((1, 0), rules.Trial(0.55, 9, 11)),
        ((2, 0), rules.Trial(0.70, 9, 20)),
        ((3, 0), rules.Trial(0.80, 9, 21)),
    ]
    assert rules.pick_weight(over, base) == (1, 0)


def test_pick_combo_can_stay_off():
    base = rules.Trial(0.5, 7, 10)
    off = ((0, 0), rules.Trial(0.5, 7, 10))
    hot = ((2, 0), rules.Trial(0.7, 10, 20))
    mild = ((1, 0), rules.Trial(0.55, 8, 13))
    assert rules.pick_combo([off, hot, mild], base) == (1, 0)
    assert rules.pick_combo([off, hot], base) == (0, 0)


def test_cv_apply_uses_only_the_other_folds():
    labels = ["human", "llm", "human", "llm"]
    modes = ["general"] * 4
    folds = [0, 0, 1, 1]
    base = [0, 0, 0, 0]
    cache = {
        (1,): [0, 10, 0, 100],
        (2,): [0, 100, 0, 10],
    }
    oof, chosen = rules.cv_apply(cache, base, labels, modes, folds, [(1,), (2,)], single=True)
    assert chosen == [(1,), (2,)]
    assert oof == [0, 10, 0, 10]


def test_score_row_scales_by_mode_and_keeps_the_base_when_off():
    off = rules.Row("human", "docs", "docs", 500, 17, [], [], (1, 1, 1, 1, 1))
    assert rules.score_row(off, (0, 0, 0, 0, 0)) == 17
    general = rules.Row("llm", "academic", "general", 500, 0, [], [], (1, 0, 0, 0, 0))
    fiction = rules.Row("llm", "fiction", "fiction", 500, 0, [], [], (1, 0, 0, 0, 0))
    assert 0 < rules.score_row(fiction, (2, 0, 0, 0, 0)) < rules.score_row(general, (2, 0, 0, 0, 0))
    scene_docs = rules.Row("llm", "docs", "docs", 500, 0, [], [], (0, 0, 1, 0, 0))
    scene_fic = rules.Row("llm", "fiction", "fiction", 500, 0, [], [], (0, 0, 1, 0, 0))
    scene_gen = rules.Row("llm", "academic", "general", 500, 0, [], [], (0, 0, 1, 0, 0))
    assert rules.score_row(scene_docs, (0, 0, 3, 0, 0)) == 0
    assert rules.score_row(scene_fic, (0, 0, 3, 0, 0)) > rules.score_row(scene_gen, (0, 0, 3, 0, 0)) > 0


def test_refuses_holdout_fresh_and_pool_paths():
    with pytest.raises(ValueError):
        rules.assert_allowed(Path("/tmp/eval/corpus_wp_holdout"))
    with pytest.raises(ValueError):
        rules.assert_allowed(Path("/tmp/eval/corpus_targeted_holdout"))
    with pytest.raises(ValueError):
        rules.assert_allowed(Path("/tmp/eval/corpus_fresh"))
    with pytest.raises(ValueError):
        rules.assert_allowed(Path("/tmp/eval/pool"))
    rules.assert_allowed(Path("/tmp/eval/corpus"))
    rules.assert_allowed(Path("/tmp/eval/corpus_wp_dev"))
