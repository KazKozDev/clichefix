"""spaCy grammar signals. Tests that need spaCy and en_core_web_sm are skipped without them."""

import pytest

from clichefix import GrammarUnavailable, analyze, load_config
from clichefix.cli import main
from clichefix.config import ConfigError
from clichefix.detectors import grammar


def _need_model():
    pytest.importorskip("spacy")
    try:
        return grammar.load_nlp()
    except GrammarUnavailable:
        pytest.skip("en_core_web_sm is not installed")


FILLER = ("The garden is behind the old house and the neighbours water it every morning. " * 14)
PARTICIPLES = ("The team shipped early, highlighting its skill. The plan held, ensuring trust. "
               "Sales rose, reflecting demand. The firm hired staff, boosting output. "
               "Costs fell, underscoring discipline. The launch went well, showing resolve. ") * 3
PASSIVES = "The door was closed. The letter was sent. The bill was paid. The room was cleaned. " * 12


def ids(report):
    return {s.id for s in report.signals}


def test_participial_signal_fires_and_replaces_the_regex_proxy():
    _need_model()
    r = analyze(FILLER + PARTICIPLES, grammar=True)
    assert "gra-participial-clauses" in ids(r)
    assert "syn-participial-clauses" not in ids(r)


def test_regex_proxy_is_used_without_grammar():
    r = analyze(FILLER + PARTICIPLES)
    assert "syn-participial-clauses" in ids(r)
    assert not any(i.startswith("gra-") for i in ids(r))


def test_plain_text_gives_no_participial_signal():
    _need_model()
    assert "gra-participial-clauses" not in ids(analyze(FILLER * 2, grammar=True))


def test_agentless_passives_are_a_counter_signal():
    _need_model()
    sig = [s for s in analyze(FILLER + PASSIVES, grammar=True).signals if s.id == "gra-agentless-passives"]
    assert sig and sig[0].weight < 0


def test_passives_with_an_agent_do_not_count():
    _need_model()
    text = FILLER + "The door was closed by the clerk. The letter was sent by the firm. " * 12
    assert "gra-agentless-passives" not in ids(analyze(text, grammar=True))


def test_nominalizations_signal():
    _need_model()
    text = ("The implementation of the transformation required the coordination of the administration "
            "and the consideration of the organization. " * 14)
    assert "gra-nominalizations" in ids(analyze(text, grammar=True))


def test_short_text_gives_no_grammar_signals():
    _need_model()
    assert not any(i.startswith("gra-") for i in ids(analyze(PARTICIPLES[:200], grammar=True)))


def test_measure_counts_per_thousand_words():
    nlp = _need_model()
    m = grammar.measure(FILLER + PARTICIPLES, nlp)
    assert m["words"] > 200 and m["participles"] > 8


def test_missing_model_gives_a_clear_error():
    with pytest.raises(GrammarUnavailable, match="clichefix\\[nlp\\]"):
        analyze("text " * 10, grammar="no_such_model_xyz")


def test_grammar_off_never_loads_spacy(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("spaCy must not be loaded")

    monkeypatch.setattr(grammar, "load_nlp", boom)
    analyze(FILLER)
    analyze(FILLER, grammar=True, detectors=False)


def test_config_and_cli(tmp_path, capsys):
    cfg = tmp_path / ".clichefix.toml"
    cfg.write_text('grammar = true\n')
    assert load_config(cfg).options()["grammar"] is True
    cfg.write_text('grammar = 3\n')
    with pytest.raises(ConfigError):
        load_config(cfg)
    f = tmp_path / "t.txt"
    f.write_text("text " * 10)
    assert main(["check", str(f), "--no-config", "--grammar-model", "no_such_model_xyz"]) == 2
    assert "clichefix[nlp]" in capsys.readouterr().err  # spaCy missing, or the model missing: both name the install command
