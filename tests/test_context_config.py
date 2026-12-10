"""Quotes, ignore comments, and the project config file."""

import json

import pytest

from clichefix import analyze, find_config, load_config
from clichefix.cli import main
from clichefix.config import ConfigError
from clichefix.context import mask_excluded


def hits(text, **kw):
    return [m.text.lower() for m in analyze(text, detectors=False, **kw).matches]


# ---- quotes
def test_block_quotes_are_skipped_by_default():
    text = "> We delve into the tapestry.\n\nPlain text that is fine."
    assert hits(text) == []


def test_block_quotes_can_be_checked():
    assert "delve" in hits("> We delve into it.", skip_quotes="none")


def test_inline_quotes_checked_unless_all():
    text = 'He wrote: "we delve into a rich tapestry of ideas" and left.'
    assert "delve" in hits(text)
    assert hits(text, skip_quotes="all") == []


def test_bad_skip_quotes_value():
    with pytest.raises(ValueError):
        mask_excluded("x", "sometimes")


def test_masking_keeps_offsets_and_newlines():
    text = "a\n> quote\nb `code` c\n"
    masked = mask_excluded(text)
    assert len(masked) == len(text)
    assert [i for i, c in enumerate(masked) if c == "\n"] == [i for i, c in enumerate(text) if c == "\n"]


# ---- ignore comments
def test_ignore_line():
    text = "We delve here. <!-- clichefix: ignore -->\nWe delve there."
    found = analyze(text, detectors=False).matches
    assert [m.start for m in found] == [text.index("delve there")]


def test_ignore_next_line():
    text = "<!-- clichefix: ignore-next -->\nWe delve here.\nWe delve there."
    found = analyze(text, detectors=False).matches
    assert [m.text for m in found] == ["delve"]
    assert found[0].start > text.index("here")


def test_ignore_works_in_other_comment_styles():
    assert hits("# Moreover, ok  # clichefix: ignore") == []
    assert hits("// we delve // clichefix: ignore") == []


# ---- disable / allow
def test_disable_marker_id_and_category():
    text = "We delve into a rich tapestry. Moreover, it works."
    assert "delve" not in hits(text, disable=["lex-delve"])
    assert hits(text, disable=["lexical", "phrasal"]) == []


def test_allow_phrase_and_word():
    text = "A seamless game-changer. We delve in."
    assert "game-changer" not in hits(text, allow=["game-changer"])
    assert hits(text, allow=["SEAMLESS", "delve", "game-changer"]) == []


def test_allow_phrase_covers_marker_inside_it():
    assert "robust" not in hits("our robust process", allow=["robust process"])


# ---- config files
def write(tmp_path, body, name=".clichefix.toml"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_load_config_values(tmp_path):
    (tmp_path / "extra").mkdir()
    path = write(tmp_path, 'mode = "docs"\nfail_above = 30\ndictionary = "extra"\n'
                           'skip_quotes = "all"\ndetectors = false\ndisable = ["format"]\nallow = ["robust"]\n')
    cfg = load_config(path)
    assert (cfg.mode, cfg.fail_above, cfg.skip_quotes, cfg.detectors) == ("docs", 30, "all", False)
    assert cfg.dictionary == (tmp_path / "extra").resolve()
    assert cfg.disable == ("format",) and cfg.allow == ("robust",)
    opts = cfg.options()
    assert opts["mode"] == "docs" and opts["dictionary_dir"] == cfg.dictionary


@pytest.mark.parametrize("body", [
    'mode = "poetry"', 'fail_above = 150', 'fail_above = "x"', 'skip_quotes = "some"',
    'detectors = "yes"', 'disable = "format"', 'allow = [1]', 'colour = "red"', "mode = ",
])
def test_bad_config_raises(tmp_path, body):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, body))


def test_pyproject_table(tmp_path):
    path = write(tmp_path, '[project]\nname = "x"\n[tool.clichefix]\nmode = "business"\n',
                 name="pyproject.toml")
    assert load_config(path).mode == "business"
    assert find_config(tmp_path) == path


def test_find_config_walks_up_and_prefers_dotfile(tmp_path):
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    write(tmp_path, 'mode = "fiction"')
    write(tmp_path, '[tool.clichefix]\nmode = "docs"', name="pyproject.toml")
    assert find_config(deep) == tmp_path / ".clichefix.toml"


def test_pyproject_without_table_is_ignored(tmp_path):
    write(tmp_path, '[project]\nname = "x"\n', name="pyproject.toml")
    found = find_config(tmp_path)
    assert found is None or found.parent != tmp_path


# ---- CLI
def test_cli_uses_config_and_flags_override(tmp_path, capsys):
    write(tmp_path, 'fail_above = 0\ndisable = ["lex-delve"]\n')
    f = tmp_path / "t.txt"
    f.write_text("We delve into it.")
    assert main(["check", str(f), "--json"]) == 0  # delve disabled, nothing above 0
    assert json.loads(capsys.readouterr().out)["matches"] == []
    assert main(["check", str(f), "--json", "--no-config", "--fail-above", "0"]) == 1


def test_cli_bad_config_exit_code(tmp_path, capsys):
    write(tmp_path, 'mode = "poetry"')
    f = tmp_path / "t.txt"
    f.write_text("text")
    assert main(["check", str(f)]) == 2
    assert "unknown mode" in capsys.readouterr().err


def test_cli_explicit_config(tmp_path):
    other = tmp_path / "other.toml"
    other.write_text("fail_above = 0\n")
    f = tmp_path / "t.txt"
    f.write_text("Certainly! Here's a tapestry. Great question!")
    assert main(["check", str(f), "--config", str(other)]) == 1
