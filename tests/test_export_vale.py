import json
import os
import re
import shutil
import subprocess

import pytest

from clichefix import analyze
from clichefix.cli import main
from clichefix.dictionary import load_markers
from clichefix.export_vale import export, to_go_regex

VALE = os.environ.get("VALE_BIN") or shutil.which("vale")
SAMPLE = ("We delve into the rich tapestry of ideas. Moreover, it is crucial to leverage a robust approach.\n"
          "It's not just a tool, it's a game-changer. I hope this helps!\n")


def test_export_writes_one_valid_rule_per_marker(tmp_path):
    res = export(tmp_path)
    files = sorted(res.folder.glob("*.yml"))
    assert len(files) == res.written >= 280
    assert {i for i, _ in res.skipped} == {"fmt-title-case-line", "lex-additionally-initial"}
    text = (res.folder / "lex-delve.yml").read_text()
    assert "extends: existence" in text and "level: warning" in text and "nonword: true" in text
    assert re.search(r"^message: 'Stock LLM phrasing: %s\.", text, re.MULTILINE)
    assert (res.folder / "README.md").exists()


def test_no_rule_uses_syntax_go_regexes_lack():
    for m in load_markers():
        pat = to_go_regex(m)
        if pat is not None:
            assert not re.search(r"\(\?<[=!]|\(\?[=!]|\\U[0-9a-fA-F]{8}", pat), m.id


def test_regenerating_replaces_old_rules_and_min_weight_filters(tmp_path):
    export(tmp_path)
    (tmp_path / "Clichefix" / "stale.yml").write_text("x")
    n_all = export(tmp_path).written
    assert not (tmp_path / "Clichefix" / "stale.yml").exists()
    assert export(tmp_path, min_weight=3).written < n_all


def test_cli_export_vale(tmp_path, capsys):
    assert main(["export-vale", str(tmp_path / "styles"), "--name", "Cf"]) == 0
    out = capsys.readouterr().out
    assert "BasedOnStyles = Cf" in out and (tmp_path / "styles" / "Cf" / "lex-delve.yml").exists()


@pytest.mark.skipif(not VALE, reason="vale is not installed (set VALE_BIN to run this test)")
def test_vale_finds_what_clichefix_finds(tmp_path):
    export(tmp_path / "styles")
    (tmp_path / ".vale.ini").write_text("StylesPath = styles\nMinAlertLevel = suggestion\n[*.md]\nBasedOnStyles = Clichefix\n")
    (tmp_path / "t.md").write_text(SAMPLE)
    out = subprocess.run([VALE, "--no-global", "--output=JSON", "t.md"], cwd=tmp_path, capture_output=True, text=True,
                         check=False)
    vale_ids = {a["Check"].split(".", 1)[1] for a in json.loads(out.stdout).get("t.md", [])}
    ours = {m.marker_id for m in analyze(SAMPLE, detectors=False).matches}
    assert vale_ids >= {"lex-delve", "lex-leverage", "lex-moreover", "phr-hope-this-helps"}
    assert vale_ids == ours
