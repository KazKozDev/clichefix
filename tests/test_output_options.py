import io
import json
import re

import pytest

from clichefix import analyze
from clichefix.cli import main
from clichefix.dictionary import dictionary_version
from clichefix.report.jsonout import SCHEMA_VERSION

BAD = "We delve into the rich tapestry of ideas, and it is not just a tool, but a game-changer. " * 12


def test_dictionary_version_is_a_date_and_reaches_the_report():
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", dictionary_version())
    assert analyze(BAD).dictionary_version == dictionary_version()


def test_json_has_versions_contributions_and_warnings(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("It's important to note that this underscores the point.")
    assert main(["check", str(f), "--no-config", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == SCHEMA_VERSION
    assert data["clichefix_version"] and data["dictionary_version"]
    assert data["contributions"] and data["warnings"]  # a one-line text is under 150 words


def test_contributions_are_ranked_and_add_up_to_the_category_totals():
    r = analyze(BAD)
    values = list(r.contributions.values())
    assert values == sorted(values, key=abs, reverse=True)
    assert sum(values) == pytest.approx(sum(r.category_scores.values()), abs=0.1)
    assert r.warnings == []  # long enough


def test_terminal_shows_share_of_score(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config"]) == 0
    out = capsys.readouterr().out
    assert "share of score" in out and "Biggest contributors" in out and "%" in out


def test_categories_filter_keeps_only_those_and_changes_the_score():
    full = analyze(BAD)
    only = analyze(BAD, categories=["lexical"])
    assert {m.category for m in only.matches} == {"lexical"}
    assert only.density_per_1000 < full.density_per_1000
    with pytest.raises(ValueError, match="unknown categories"):
        analyze(BAD, categories=["nope"])


def test_min_weight_drops_weak_hits():
    full = analyze(BAD)
    strong = analyze(BAD, min_weight=3)
    assert 0 < len(strong.matches) < len(full.matches)
    assert all(m.weight >= 3 for m in strong.matches)


def test_cli_filters(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config", "--json", "--categories", "lexical, phrasal", "--min-weight", "2"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["matches"] and {m["category"] for m in data["matches"]} <= {"lexical", "phrasal"}
    assert all(m["weight"] >= 2 for m in data["matches"])
    assert main(["check", str(f), "--no-config", "--categories", "bogus"]) == 2
    assert "unknown categories" in capsys.readouterr().err


def test_empty_input_gives_a_clear_message(tmp_path, capsys, monkeypatch):
    empty = tmp_path / "e.txt"
    empty.write_text("  \n")
    assert main(["check", str(empty), "--no-config"]) == 2
    assert "empty" in capsys.readouterr().err
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert main(["check", "--no-config"]) == 2
    assert "empty" in capsys.readouterr().err


def test_terminal_stdin_without_a_pipe_does_not_hang(capsys, monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True

    monkeypatch.setattr("sys.stdin", Tty(""))
    assert main(["check", "--no-config"]) == 2
    assert "no input" in capsys.readouterr().err


def test_missing_file_is_a_clean_error(tmp_path, capsys):
    assert main(["check", str(tmp_path / "nope.txt"), "--no-config"]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_short_text_warning_in_terminal_and_html(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("Great question! I hope this helps!")
    html = tmp_path / "r.html"
    assert main(["check", str(f), "--no-config", "--html", str(html)]) == 0
    assert "less reliable" in capsys.readouterr().out
    assert "less reliable" in html.read_text()


def test_terminal_output_works_without_rich(tmp_path, capsys, monkeypatch):
    from clichefix.report import terminal

    monkeypatch.setattr(terminal, "Console", None)  # what happens when rich is not installed
    f = tmp_path / "t.txt"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config"]) == 0
    out = capsys.readouterr().out
    assert "share of score" in out and "Score:" in out and "\x1b[" not in out
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "a.txt").write_text(BAD)
    assert main(["check", str(folder), "--no-config"]) == 0
    assert "worst first" in capsys.readouterr().out
