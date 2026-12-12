"""Predictability (Binoculars): an optional extra number next to the score. Off by default, never changes the score."""

import dataclasses
import os

import pytest

from clichefix import analyze
from clichefix.cli import main
from clichefix.detectors import predictability
from clichefix.report.jsonout import report_dict
from clichefix.report.terminal import render_terminal

TEXT = "We delve into the rich tapestry of ideas that shapes how people write and read today. " * 12
OBSERVER = os.environ.get("CLICHEFIX_TEST_OBSERVER")
PERFORMER = os.environ.get("CLICHEFIX_TEST_PERFORMER")


def test_it_is_off_by_default():
    report = analyze(TEXT)

    assert report.predictability is None and report.predictability_models is None


def test_missing_models_raise_a_clear_error_and_never_download(tmp_path):
    with pytest.raises(predictability.PredictabilityUnavailable):
        analyze(TEXT, predictability=(str(tmp_path / "no-observer"), str(tmp_path / "no-performer")))


def test_a_short_text_is_not_measured_and_does_not_load_the_models(tmp_path):
    report = analyze("A short text.", predictability=(str(tmp_path / "x"), str(tmp_path / "y")))

    assert report.predictability is None
    assert any("predictability" in w for w in report.warnings)


def test_the_number_is_in_the_json_and_the_terminal_report():
    report = dataclasses.replace(analyze(TEXT), predictability=0.64, predictability_models="obs + perf")

    assert report_dict(report)["predictability"] == 0.64
    assert report_dict(report)["predictability_models"] == "obs + perf"


def test_the_terminal_report_explains_the_number(capsys):
    report = dataclasses.replace(analyze(TEXT), predictability=0.64, predictability_models="obs + perf")

    render_terminal(TEXT, report)

    out = capsys.readouterr().out
    assert "Predictability: 0.64" in out
    assert "not part of the score" in out


def test_the_cli_reports_missing_models_without_a_traceback(tmp_path, capsys):
    path = tmp_path / "draft.txt"
    path.write_text(TEXT, encoding="utf-8")

    code = main(["check", str(path), "--predictability-models", str(tmp_path / "a"), str(tmp_path / "b")])

    assert code == 2
    assert "clichefix:" in capsys.readouterr().err


@pytest.mark.skipif(not (OBSERVER and PERFORMER), reason="needs two local models: CLICHEFIX_TEST_OBSERVER and CLICHEFIX_TEST_PERFORMER")
def test_with_two_models_it_fills_the_number_without_changing_the_score():
    plain = analyze(TEXT)
    measured = analyze(TEXT, predictability=(OBSERVER, PERFORMER))

    assert measured.predictability is not None and measured.predictability > 0
    assert measured.score == plain.score
