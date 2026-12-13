"""Batch-1 markers, rules, and the optional logistic score. No corpus reads."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from clichefix import analyze
from clichefix.dictionary import load_markers
from clichefix.logistic import THRESHOLD, load_logistic, logistic_value

SLOP = (
    "slop:could hear", "slop:face pale", "slop:figure emerged", "slop:fingers flying across",
    "slop:held breath", "slop:leaned forward", "slop:looked like", "slop:raised eyebrow",
    "slop:would never", "slop:young woman",
)
FICTION = ("g2:i d", "w:bread", "w:hollow", "g2:the rain", "w:bakery")
STAGE = ("2/40", "18/80", "5/40", "49/80", "15/40", "38/40", "4/40", "30/40")


def test_fifteen_markers_keep_frozen_ids_weights_and_grade():
    by_id = {m.id: m for m in load_markers()}
    for marker_id in SLOP:
        marker = by_id[marker_id]
        assert marker.category == "phrasal" and marker.weight == 2 and marker.evidence == "C"
        assert "slop-score MIT list" in marker.explanation_en
    for marker_id in FICTION:
        marker = by_id[marker_id]
        assert marker.category == "fiction" and marker.weight == 2 and marker.evidence == "C"
        assert "WritingPrompts mirror pairs" in marker.explanation_en
    for marker in (*SLOP, *FICTION):
        note = by_id[marker].explanation_en
        for bit in STAGE:
            assert bit in note
    assert "slop:first time" not in by_id
    assert "rule3" not in by_id


def test_slop_phrases_match_the_words_and_not_a_longer_word():
    text = "She could hear a young woman. Her face pale, she leaned forward and held breath."
    ids = {m.marker_id for m in analyze(text, detectors=False).matches}
    assert {"slop:could hear", "slop:young woman", "slop:face pale", "slop:leaned forward",
            "slop:held breath"} <= ids
    assert "slop:could hear" not in {m.marker_id for m in analyze("could hearing", detectors=False).matches}


def test_fiction_keys_match_the_written_forms():
    straight = analyze("I'd buy bread in the rain near the bakery. The hall was hollow.", detectors=False)
    curly = analyze("I\u2019d buy bread.", detectors=False)
    spaced = analyze("I d buy bread.", detectors=False)
    assert {m.marker_id for m in straight.matches} >= set(FICTION)
    assert any(m.marker_id == "g2:i d" for m in curly.matches)
    assert any(m.marker_id == "g2:i d" for m in spaced.matches)
    assert not any(m.marker_id == "w:bread" for m in analyze("gingerbread", detectors=False).matches)
    assert not any(m.marker_id == "w:hollow" for m in analyze("hollowed", detectors=False).matches)


def test_rules_fire_once_with_frozen_weights():
    from clichefix.detectors.batch_rules import detect

    staccato = " ".join(["Go now."] * 8)
    hits = {m.marker_id: m for m in detect(staccato)}
    assert set(hits) == {"rule-staccato"}
    assert hits["rule-staccato"].weight == 1 and hits["rule-staccato"].category == "structural"
    assert detect(" ".join(["Go now."] * 7)) == []
    assert detect(" ".join(["The afternoon stayed warm and very quiet."] * 8)) == []

    colon = "Hello there. The result is clear: the study found a pattern that supports the claim in full."
    colon_hits = [m for m in detect(colon) if m.marker_id == "rule-rhetorical_colon"]
    assert len(colon_hits) == 1 and colon_hits[0].weight == 1 and colon_hits[0].category == "structural"
    assert colon_hits[0].start == colon.index("The result")
    assert detect("Figure 1: the chart shows the result that supports the main claim here today.") == []
    assert detect("Meet at 3:00 and then the team found a result that supports the claim in the report.") == []

    pivot = "Hello. This is not a costume at all but the real coat. She didn't stop, just looked ahead."
    pivot_hits = [m for m in detect(pivot) if m.marker_id == "rule-corrective_pivot"]
    assert len(pivot_hits) == 1 and pivot_hits[0].weight == 3 and pivot_hits[0].category == "phrasal"
    assert pivot_hits[0].start == pivot.index("not a costume")
    assert detect("This is not only a coat but a real one from the hall.") == []
    assert all(m.explanation_en and m.suggestion for m in detect(staccato) + colon_hits + pivot_hits)


def test_logistic_file_is_the_frozen_dot_product():
    data = load_logistic()
    assert data["intercept"] == -1.8835126206324344
    assert data["threshold"] == 3.039639573142114
    assert THRESHOLD == data["threshold"]
    source = (Path(__file__).resolve().parents[1] / "src" / "clichefix" / "logistic.py").read_text(encoding="utf-8")
    assert "3.039639573142114" not in source  # the cut lives only in data/logistic.json
    assert len(data["weights"]) == 37
    assert "rule3" not in data["weights"] and "slop:first time" not in data["weights"]
    report = SimpleNamespace(category_scores={"phrasal": 2.0}, contributions={"slop:could hear": 4.0})
    expect = (data["intercept"] + data["weights"]["category/phrasal"] * 2
              + data["weights"]["slop:could hear"] * 4)
    assert logistic_value(report) == pytest.approx(expect)
    assert logistic_value(SimpleNamespace(category_scores={}, contributions={})) == pytest.approx(data["intercept"])


def test_logistic_flags_only_strictly_above_the_cut():
    from clichefix.logistic import logistic_flag

    assert logistic_flag(THRESHOLD) is False
    assert logistic_flag(THRESHOLD + 1e-12) is True


def test_config_and_cli_name_the_score(tmp_path, capsys):
    from clichefix.cli import main
    from clichefix.config import ConfigError, parse_config

    cfg = parse_config({"score": "logistic"}, tmp_path / ".clichefix.toml")
    assert cfg.options()["score"] == "logistic"
    assert "score" not in parse_config({}, tmp_path / ".clichefix.toml").options()
    with pytest.raises(ConfigError):
        parse_config({"score": "nope"}, tmp_path / "x.toml")
    path = tmp_path / "t.txt"
    path.write_text("She could hear the door.\n", encoding="utf-8")
    assert main(["check", str(path), "--no-config", "--no-detectors", "--score", "logistic"]) == 0
    out = capsys.readouterr().out
    assert "logistic" in out and "hand" in out
    assert "Alternative score (logistic):" in out
    assert "does not change the main score" in out
    flat = " ".join(out.split())
    assert "On our 252 test texts" in flat and "not proof of who wrote it" in flat
    assert "wrong for about" in flat and "between" in flat and "half and half" in flat
    assert "Measured on the texts these scores were tuned on" in flat
    assert main(["check", str(path), "--no-config", "--no-detectors"]) == 0
    plain = " ".join(capsys.readouterr().out.split())
    assert "(hand," in plain and "Alternative score" not in plain and "On our 252 test texts" not in plain


def test_default_score_stays_hand_and_logistic_is_opt_in():
    text = "She could hear the rain."
    hand = analyze(text, detectors=False)
    chosen = analyze(text, detectors=False, score="logistic")
    assert hand.score_name == "hand" and hand.logistic_score is None
    assert chosen.score == hand.score and chosen.label == hand.label
    assert chosen.score_name == "logistic" and chosen.logistic_score is not None
    assert chosen.logistic_cut == THRESHOLD
    from clichefix.report.html import render_html
    from clichefix.report.terminal import score_line

    assert "Alternative score" not in score_line(hand)
    assert "Alternative score" not in render_html(text, hand)
    page = render_html(text, chosen)
    assert "Alternative score (logistic):" in page and "does not change the main score" in page
    assert f"<b>{chosen.score}/100</b> (hand)" in page
    with pytest.raises(ValueError):
        analyze(text, score="nope")
