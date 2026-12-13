"""Diversity-bonus comparison helpers (pure functions only)."""

import math
import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import diversity_check as dc


def test_score_matches_live_formula_without_bonus():
    # density 35, one positive category: any step gives 63
    assert dc.score_with_step(35.0, 1, 0.0) == 63
    assert dc.score_with_step(35.0, 1, 0.1) == 63


def test_score_bonus_grows_with_categories():
    # density 35, three positive categories, step 0.1: bonus 1.2 -> 70
    assert dc.score_with_step(35.0, 3, 0.1) == round(100 * (1 - math.exp(-1.2)))
    assert dc.score_with_step(35.0, 3, 0.1) == 70
    assert dc.score_with_step(35.0, 3, 0.0) == 63


def test_zero_density_scores_zero():
    assert dc.score_with_step(0.0, 5, 0.1) == 0


def test_flagged_uses_mode_cutoff():
    assert dc.is_flagged(40, "general") is True
    assert dc.is_flagged(39, "general") is False
    assert dc.is_flagged(29, "fiction") is True


def test_extra_step_is_dev_only_and_the_decision_stays_0_1():
    assert dc.steps_for("dev") == (0.0, 0.05, 0.1)
    assert dc.steps_for("holdout") == (0.1,)
    assert dc.DECISION == 0.1
    assert "same holds on holdout" not in (dc.__doc__ or "")


def test_printed_steps_keep_the_extra_step_off_holdout(monkeypatch, capsys):
    class _D:
        def __init__(self, label):
            self.label = label
            self.mode = "general"
            self.genre = "docs"

    class _R:
        def __init__(self):
            self.matches = []
            self.words = 500
            self.signals = []

    monkeypatch.setattr(dc, "load_docs", lambda *args, **kwargs: [_D("human"), _D("llm")])
    monkeypatch.setattr(dc, "analyze_docs", lambda docs: [_R(), _R()])
    dc.main()
    dev, hold = capsys.readouterr().out.split("== main holdout", maxsplit=1)
    assert "0.05" in dev
    assert "0.05" not in hold
    assert "step 0.1" in hold
    assert "keep 0.1" in dev


def test_summarize_counts_flags_and_auc():
    class _D:
        def __init__(self, label, mode):
            self.label = label
            self.mode = mode

    docs = [_D("human", "general"), _D("human", "general"),
            _D("llm", "general"), _D("llm", "fiction")]
    out = dc.summarize(docs, [10, 20, 60, 35])
    assert (out["flagged_human"], out["n_human"]) == (0, 2)
    assert (out["flagged_llm"], out["n_llm"]) == (2, 2)
    assert out["auc"] == 1.0
