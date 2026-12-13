import sys
from pathlib import Path

import pytest

from clichefix.models import Match, Report, Signal
from clichefix.scoring import score_matches

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

import academic_fix as fx

FLOOR = 0.8196 - 0.005


def _report(matches=(), signals=(), words=500):
    score, cats, density = score_matches(list(matches), words, list(signals))
    return Report(score=score, label="light", words=words, matches=list(matches),
                  signals=list(signals), category_scores=cats, density_per_1000=density)


def _match(marker_id, weight=2):
    return Match(marker_id, "lexical", "x", 0, 8, marker_id, weight, "")


def _signal(sid, value, weight=1):
    return Signal(sid, "structural", "x", weight, "A", value, value, "")


def _rows(target_flags, model_flags, auc=0.9):
    target = {name: (target_flags, 50, model_flags, 50, auc) for name in fx.ORDER}
    main = {name: (7, 119, 68, 133, 0.9) for name in fx.ORDER}
    return target, main


def test_parameter_counts_and_order():
    counts = [fx.parameter_count(fx.VARIANTS[name]) for name in fx.ORDER]
    assert counts == [1, 1, 1, 2, 2, 2, 3, 4]
    assert fx.ORDER[0] == "1"


def test_participial_floor_keeps_the_upper_band_only():
    low = _report(signals=[_signal("syn-participial-clauses", 9.99)])
    high = _report(signals=[_signal("syn-participial-clauses", 10)])
    other = _report(signals=[_signal("str-triads", 20)])
    assert fx.apply_fix("academic", low, fx.VARIANTS["1"]) < low.score
    assert fx.apply_fix("academic", high, fx.VARIANTS["1"]) == high.score
    assert fx.apply_fix("academic", other, fx.VARIANTS["1"]) == other.score
    assert fx.apply_fix("fiction", low, fx.VARIANTS["1"]) == low.score


def test_richness_floor_uses_the_stored_value():
    low = _report(signals=[_signal("div-rich-vocabulary", 0.734, weight=1)])
    edge = _report(signals=[_signal("div-rich-vocabulary", 0.735, weight=2)])
    assert fx.apply_fix("academic", low, fx.VARIANTS["2"]) < low.score
    assert fx.apply_fix("academic", edge, fx.VARIANTS["2"]) == edge.score
    assert fx.apply_fix("business", low, fx.VARIANTS["2"]) == low.score


def test_plays_a_role_drops_and_leaves_other_words():
    plays = _match("phr-plays-a-role")
    valuable = _match("lex-valuable")
    both = _report([plays, valuable])
    assert fx.apply_fix("academic", both, fx.VARIANTS["3"]) == _report([valuable]).score
    assert fx.apply_fix("docs", both, fx.VARIANTS["3"]) == both.score


def test_ordinary_zero_is_only_on_the_last_variant():
    words = [_match("lex-furthermore"), _match("lex-paramount"), _match("lex-valuable"),
             _match("phr-plays-a-role")]
    report = _report(words)
    kept = _report([_match("lex-valuable")])
    still = _report([_match("lex-furthermore"), _match("lex-paramount"), _match("lex-valuable")])
    assert fx.apply_fix("academic", report, fx.VARIANTS["1+2+3+ordinary"]) == kept.score
    assert fx.apply_fix("academic", report, fx.VARIANTS["1+2+3"]) == still.score
    assert fx.apply_fix("academic", report, fx.Fix()) == report.score


def test_gates_use_the_stated_counts_and_auc_floor():
    good_t = (5, 50, 44, 50, 0.5)
    good_m = (7, 119, 68, 133, FLOOR)
    assert fx.passes(good_t, good_m)
    assert fx.passes((0, 50, 50, 50, 0.5), (6, 119, 70, 133, 0.9))
    assert not fx.passes((6, 50, 44, 50, 0.9), good_m)
    assert not fx.passes((5, 50, 43, 50, 0.9), good_m)
    assert not fx.passes(good_t, (8, 119, 68, 133, 0.9))
    assert not fx.passes(good_t, (7, 119, 67, 133, 0.9))
    assert not fx.passes(good_t, (7, 119, 68, 133, FLOOR - 1e-9))
    assert not fx.passes((5, 49, 44, 50, 0.9), good_m)
    assert not fx.passes(good_t, (7, 119, 68, 133, None))


def test_choose_is_the_earliest_smallest_pass():
    target, main = _rows(6, 50)
    assert fx.choose(target, main) is None
    target["2"] = (5, 50, 44, 50, 0.9)
    target["1+2"] = (1, 50, 50, 50, 0.9)
    assert fx.choose(target, main) == "2"
    for name in fx.ORDER:
        target[name] = (5, 50, 44, 50, 0.9)
    assert fx.choose(target, main) == "1"


def test_holdout_refuses_without_frozen_parameters():
    with pytest.raises(SystemExit, match="refusing"):
        fx.require_frozen(None)
    with pytest.raises(SystemExit, match="refusing"):
        fx.require_frozen("baseline")
    assert fx.require_frozen("1") is fx.VARIANTS["1"]


def test_academic_cut_follows_the_detector_not_a_folder():
    assert fx.is_academic_mode("academic")
    assert not fx.is_academic_mode("general")
    assert fx.library_mode("Influenza remains a major cause of disease in the elderly.") != "academic"
    assert fx.cut_for("academic", 55) == 55
    assert fx.cut_for("fiction", 55) == 29
    assert fx.cut_for("general", 70) == 40
    plain = [("human", "general", 45, 10), ("llm", "general", 45, 10)]
    assert fx.flag_count(plain, 70, False) == (1, 1, 1, 1)
    academic = [("human", "academic", 45, 10), ("llm", "academic", 80, 80)]
    assert fx.flag_count(academic, 50, False) == (0, 1, 1, 1)
    assert fx.flag_count(academic, 50, True) == (0, 1, 1, 1)
    fiction = [("human", "fiction", 30, 30)]
    assert fx.flag_count(fiction, 70, False) == (1, 1, 0, 0)


def test_cut_gate_and_lowest_c():
    assert fx.cut_passes((5, 50, 44, 50), 23, 25, (1, 1), (1, 1))
    assert not fx.cut_passes((5, 50, 44, 50), 22, 25, (1, 1), (1, 1))
    assert not fx.cut_passes((6, 50, 50, 50), 25, 25, (1, 1), (1, 1))
    assert not fx.cut_passes((5, 50, 43, 50), 25, 25, (1, 1), (1, 1))
    assert not fx.cut_passes((5, 50, 44, 50), 25, 25, (2, 1), (1, 1))
    alone = {c: False for c in range(41, 71)}
    combined = dict(alone)
    combined[42] = True
    alone[43] = True
    combined[43] = True
    assert fx.lowest_cut(alone, combined) == ("1+2+3", 42)
    alone[42] = True
    assert fx.lowest_cut(alone, combined) == ("alone", 42)
    assert fx.lowest_cut({c: False for c in range(41, 71)}, {c: False for c in range(41, 71)}) is None


def test_cut_sweep_without_a_detector_refuses(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("scored")

    monkeypatch.setattr(fx, "load_docs", boom)
    with pytest.raises(SystemExit, match="academic_detect"):
        fx.main(["--cuts"])


def test_holdout_refuses_without_a_frozen_cut():
    with pytest.raises(SystemExit, match="refusing"):
        fx.require_cut(None)
    with pytest.raises(SystemExit, match="refusing"):
        fx.require_cut(40)
    assert fx.require_cut(41) == 41
