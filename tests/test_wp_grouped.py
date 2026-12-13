"""Grouped folds, prompt-echo measurement, and small-batch choice (all pure)."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import wp_fiction_markers as wfm


def _doc(label, genre, mode, prompt_id, fname):
    from types import SimpleNamespace

    return SimpleNamespace(label=label, genre=genre, mode=mode, prompt_id=prompt_id,
                           file=fname)


def test_grouped_folds_keep_each_prompt_in_one_fold():
    docs = [_doc("human", "fiction", "fiction", "", f"human/wp-{i:03d}.txt") for i in range(1, 7)]
    docs += [_doc("llm", "fiction", "fiction", f"wp-{i:03d}", f"m__wp-{i:03d}__plain.txt")
             for i in (1, 2)]
    folds = wfm.grouped_folds(docs, seed=1)
    assert sorted(i for fold in folds for i in fold) == list(range(len(docs)))
    placement = {}
    for fold_no, fold in enumerate(folds):
        for i in fold:
            pid = "wp-" + docs[i].file.split("wp-")[1][:3]
            assert placement.setdefault(pid, fold_no) == fold_no, pid


def test_grouped_folds_are_deterministic():
    docs = [_doc("human", "fiction", "fiction", "", f"human/wp-{i:03d}.txt") for i in range(1, 11)]
    assert wfm.grouped_folds(docs, seed=4) == wfm.grouped_folds(docs, seed=4)


def test_prompt_contains_unigram_and_phrase():
    toks = ["write", "a", "story", "about", "tuesday"]
    assert wfm.prompt_contains(toks, ("tuesday",)) is True
    assert wfm.prompt_contains(toks, ("story", "about")) is True
    assert wfm.prompt_contains(toks, ("about", "story")) is False
    assert wfm.prompt_contains(toks, ("mars",)) is False


def test_echo_fraction_counts_texts_whose_prompt_has_it():
    assert wfm.echo_fraction(4, 3) == 0.75
    assert wfm.echo_fraction(0, 0) == 0.0


def test_echo_drop_rule_majority():
    assert wfm.echo_drop(10, 6) is True
    assert wfm.echo_drop(10, 5) is False
    assert wfm.echo_drop(10, 0) is False


def test_select_top_k_takes_best_gap_first():
    ranked = [{"key": "a", "gap": 1.0}, {"key": "b", "gap": 3.0}, {"key": "c", "gap": 2.0}]
    assert wfm.select_top_k(ranked, 2) == ["b", "c"]
    assert wfm.select_top_k(ranked, 99) == ["b", "c", "a"]


def test_choose_combo_prefers_fewer_then_lighter():
    base_wp, base_main = 2, 7
    cands = [
        {"k": 20, "w": 2, "oof_auc": 0.80, "wp_h": 4, "main_h": 7},
        {"k": 10, "w": 2, "oof_auc": 0.80, "wp_h": 4, "main_h": 7},
        {"k": 10, "w": 1, "oof_auc": 0.80, "wp_h": 4, "main_h": 7},
    ]
    assert wfm.choose_combo(cands, base_wp + 2, base_main) == (10, 1)


def test_choose_combo_rejects_more_human_flags():
    cands = [{"k": 5, "w": 1, "oof_auc": 0.99, "wp_h": 3, "main_h": 8},
             {"k": 5, "w": 1, "oof_auc": 0.80, "wp_h": 4, "main_h": 7}]
    assert wfm.choose_combo(cands, 2 + 2, 7) == (5, 1)


def test_choose_combo_returns_none_when_nothing_passes():
    cands = [{"k": 5, "w": 1, "oof_auc": 0.99, "wp_h": 5, "main_h": 7},
             {"k": 5, "w": 1, "oof_auc": 0.80, "wp_h": 4, "main_h": 8}]
    assert wfm.choose_combo(cands, 2 + 2, 7) is None
