"""Era on/off comparison on the main corpus (tests only pure helpers)."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import era_check as ec


class _Doc:
    def __init__(self, label, genre, mode):
        self.label = label
        self.genre = genre
        self.mode = mode


class _Report:
    def __init__(self, score):
        self.score = score


def test_flagged_uses_mode_correct_cutoff():
    assert ec.is_flagged(40, "general") is True
    assert ec.is_flagged(39, "general") is False
    assert ec.is_flagged(29, "fiction") is True
    assert ec.is_flagged(28, "fiction") is False
    assert ec.is_flagged(70, "docs") is True


def _sample():
    docs = [_Doc("human", "academic", "general"), _Doc("human", "academic", "general"),
            _Doc("llm", "academic", "general"), _Doc("llm", "fiction", "fiction")]
    reports = [_Report(10), _Report(20), _Report(60), _Report(30)]
    return docs, reports


def test_summarize_counts_and_rates():
    docs, reports = _sample()
    out = ec.summarize(docs, reports)
    assert out["n_human"] == 2 and out["n_llm"] == 2
    assert out["flagged_human"] == 0
    assert out["flagged_llm"] == 2  # 60 in general, 30 in fiction (>= 29)
    assert out["mean_human"] == 15.0
    assert out["auc"] == 1.0


def test_summarize_empty_side_gives_no_auc():
    docs = [_Doc("human", "academic", "general")]
    out = ec.summarize(docs, [_Report(10)])
    assert out["auc"] is None
    assert out["flagged_llm"] == 0


def test_header_keeps_flag_counts_when_auc_is_missing():
    line = ec.header("dev", None, {
        "flagged_human": 3, "n_human": 4, "flagged_llm": 1, "n_llm": 2, "auc": None,
    })
    assert "3/4" in line and "1/2" in line and "no AUC" in line


def test_main_loads_each_split_once_and_chooses_nothing(monkeypatch, capsys):
    import sys

    calls = []
    monkeypatch.setattr(sys, "argv", ["era_check.py"])
    monkeypatch.setattr(ec, "load_docs", lambda corpus, split: calls.append(split) or [])
    monkeypatch.setattr(ec, "analyze_docs", lambda docs, era=None: [])
    monkeypatch.setattr(ec, "summarize", lambda docs, reports: {
        "n_human": 1, "n_llm": 0, "mean_human": 1.0, "mean_llm": 0.0,
        "flagged_human": 1, "flagged_llm": 0, "auc": None,
    })
    ec.main()
    assert calls == ["dev", "holdout"]
    out = capsys.readouterr().out
    assert "nothing is chosen" in out
    assert "1/1" in out
