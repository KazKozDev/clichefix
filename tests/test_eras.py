from datetime import date

import pytest

from clichefix import analyze, load_config
from clichefix.cli import main
from clichefix.config import ConfigError
from clichefix.dictionary import DictionaryError, load_markers
from clichefix.eras import ADJACENT_FACTOR, ERAS, OTHER_FACTOR, era_factor, resolve_era


def weight(text, marker_text, **kw):
    return next(m.weight for m in analyze(text, detectors=False, **kw).matches
                if m.text.lower() == marker_text)


def test_resolve_names_and_dates():
    assert resolve_era(None) is None
    assert resolve_era("gpt4o") == "gpt4o"
    assert resolve_era("2023-03") == "gpt4"
    assert resolve_era("2024-06-30") == "gpt4"
    assert resolve_era("2024-07-01") == "gpt4o"
    assert resolve_era(date(2025, 9, 1)) == "gpt5"
    assert resolve_era("2026-12") == "gpt6"
    assert resolve_era("2021-05") is None  # before the first era: no adjustment


@pytest.mark.parametrize("bad", ["gpt7", "2025", "2025-13", "March 2025", "2025-02-31"])
def test_resolve_rejects_bad_values(bad):
    with pytest.raises(ValueError):
        resolve_era(bad)


def test_factor_rules():
    assert era_factor((), "gpt5") == 1.0 and era_factor(("gpt4",), None) == 1.0
    assert era_factor(("gpt4", "gpt4o"), "gpt4o") == 1.0
    assert era_factor(("gpt4",), "gpt4o") == ADJACENT_FACTOR
    assert era_factor(("gpt4",), "gpt6") == OTHER_FACTOR
    assert era_factor(("gpt4", "gpt6"), "gpt5") == ADJACENT_FACTOR  # next to a listed era


def test_delve_counts_less_in_a_later_era():
    base = weight("We delve into it.", "delve")
    assert weight("We delve into it.", "delve", era="gpt4") == base
    assert weight("We delve into it.", "delve", era="gpt4o") == pytest.approx(base * ADJACENT_FACTOR)
    assert weight("We delve into it.", "delve", era="gpt6") == pytest.approx(base * OTHER_FACTOR)


def test_date_selects_the_same_era():
    assert weight("We delve into it.", "delve", era="2026-09") == weight("We delve into it.", "delve", era="gpt6")


def test_unmarked_markers_and_detectors_are_unaffected():
    text = "Great question! " + "word " * 10
    assert weight(text, "great question", era="gpt6") == weight(text, "great question")
    r = analyze("Why does this matter? Because trust is everything.", era="gpt6")
    assert any(m.marker_id == "det-question-then-answer" and m.weight == 2.0 for m in r.matches)


def test_era_lowers_score_of_old_style_text():
    text = "We delve into a rich tapestry; a testament to its intricate, vibrant landscape. " * 5
    assert analyze(text, era="gpt6").score < analyze(text).score


def test_all_dictionary_eras_are_known():
    assert {e for m in load_markers() for e in m.era} <= set(ERAS)


def test_unknown_era_in_dictionary_is_rejected(tmp_path):
    fam = load_markers()[0].family
    (tmp_path / "x.yaml").write_text(
        f"category: lexical\nmarkers:\n- {{id: x-a, family: {fam}, kind: word, pattern: alpha,"
        " weight: 1, evidence: D, era: [gpt9]}\n")
    with pytest.raises(DictionaryError):
        load_markers(tmp_path)


def test_config_and_cli(tmp_path, capsys):
    cfg = tmp_path / ".clichefix.toml"
    cfg.write_text('era = "gpt6"\n')
    assert load_config(cfg).options()["era"] == "gpt6"
    cfg.write_text('era = "gpt9"\n')
    with pytest.raises(ConfigError):
        load_config(cfg)
    f = tmp_path / "t.txt"
    f.write_text("We delve into it.")
    assert main(["check", str(f), "--no-config", "--era", "gpt6"]) == 0
    assert main(["check", str(f), "--no-config", "--era", "nope"]) == 2
    assert "unknown era" in capsys.readouterr().err
