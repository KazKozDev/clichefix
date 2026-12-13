"""Config key `predictability`: true/false or a pair of model names, like --predictability.

No test here may load language models: parsing is checked directly, and the CLI
path is checked by capturing the kwargs that reach `analyze` (mocked).
"""

from types import SimpleNamespace

import pytest

from clichefix import cli
from clichefix.config import ConfigError, load_config


def write(tmp_path, body):
    path = tmp_path / ".clichefix.toml"
    path.write_text(body, encoding="utf-8")
    return path


def base_args(**kw):
    d = {"mode": None, "era": None, "grammar": False, "grammar_model": None,
         "classifier": False, "classifier_model": None, "predictability": False,
         "predictability_models": None, "categories": None, "min_weight": 0,
         "dictionary": None, "no_detectors": False, "commit_msg": False,
         "comments": False}
    d.update(kw)
    return SimpleNamespace(**d)


def test_true_reaches_options(tmp_path):
    cfg = load_config(write(tmp_path, "predictability = true\n"))
    assert cfg.predictability is True
    assert cfg.options()["predictability"] is True


def test_pair_reaches_options_as_tuple(tmp_path):
    cfg = load_config(write(tmp_path, 'predictability = ["obs-model", "perf-model"]\n'))
    assert cfg.predictability == ("obs-model", "perf-model")
    assert cfg.options()["predictability"] == ("obs-model", "perf-model")


def test_pair_with_existing_folder_resolves(tmp_path):
    (tmp_path / "obs").mkdir()
    cfg = load_config(write(tmp_path, 'predictability = ["obs", "perf-model"]\n'))
    assert cfg.predictability[0] == str((tmp_path / "obs").resolve())
    assert cfg.predictability[1] == "perf-model"


def test_default_off_and_absent_from_options(tmp_path):
    cfg = load_config(write(tmp_path, 'mode = "docs"\n'))
    assert cfg.predictability is False
    assert "predictability" not in cfg.options()


def test_explicit_false_absent_from_options(tmp_path):
    cfg = load_config(write(tmp_path, "predictability = false\n"))
    assert "predictability" not in cfg.options()


@pytest.mark.parametrize("body", [
    'predictability = "yes"',
    "predictability = 1",
    'predictability = ["only-one"]',
    'predictability = ["one", "two", "three"]',
    "predictability = [1, 2]",
    "predictability = []",
])
def test_invalid_values_fail_with_clear_message(tmp_path, body):
    with pytest.raises(ConfigError, match="predictability must be true, false or a pair"):
        load_config(write(tmp_path, body + "\n"))


def capture_analyze(monkeypatch):
    seen = {}
    real_analyze = cli.analyze

    def fake(text, **kw):
        seen.update(kw)
        return real_analyze(text, detectors=False)

    monkeypatch.setattr(cli, "analyze", fake)
    return seen


def test_cli_flag_alone_reaches_analyze(tmp_path, monkeypatch):
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f), "--predictability", "--no-config"]) == 0
    assert seen.get("predictability") is True


def test_cli_models_flag_reaches_analyze_as_tuple(tmp_path, monkeypatch):
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f), "--predictability-models", "obs", "perf", "--no-config"]) == 0
    assert seen.get("predictability") == ("obs", "perf")


def test_config_true_reaches_analyze_without_flag(tmp_path, monkeypatch):
    write(tmp_path, "predictability = true\n")
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f)]) == 0
    assert seen.get("predictability") is True


def test_config_pair_reaches_analyze_without_flag(tmp_path, monkeypatch):
    write(tmp_path, 'predictability = ["obs-model", "perf-model"]\n')
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f)]) == 0
    assert seen.get("predictability") == ("obs-model", "perf-model")


def test_cli_models_flag_overrides_config_true(tmp_path, monkeypatch):
    write(tmp_path, "predictability = true\n")
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f), "--predictability-models", "obs", "perf"]) == 0
    assert seen.get("predictability") == ("obs", "perf")


def test_cli_flag_overrides_config_pair(tmp_path, monkeypatch):
    write(tmp_path, 'predictability = ["cfg-obs", "cfg-perf"]\n')
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f), "--predictability"]) == 0
    assert seen.get("predictability") is True


def test_no_flag_no_config_stays_off(tmp_path, monkeypatch):
    f = tmp_path / "t.txt"
    f.write_text("Plain text with no markers at all, just ordinary words.")
    seen = capture_analyze(monkeypatch)
    assert cli.main(["check", str(f), "--no-config"]) == 0
    assert "predictability" not in seen


def test_opts_flag_overrides_config_pair_directly(tmp_path):
    cfg = load_config(write(tmp_path, 'predictability = ["cfg-obs", "cfg-perf"]\n'))
    opts = cli._opts(base_args(predictability_models=["cli-obs", "cli-perf"]), cfg, None)
    assert opts["predictability"] == ("cli-obs", "cli-perf")
