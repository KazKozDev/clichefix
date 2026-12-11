"""Baseline file: known findings stay quiet, new ones count, line shifts do not matter."""

import json

from clichefix import analyze, baseline
from clichefix.cli import main

OLD = ("We will delve into the rich tapestry of modern work. It is important to note that teams "
       "leverage robust solutions to navigate the ever-evolving landscape.\n") * 3
NEW_LINE = "In today's fast-paced world, we must foster a culture that unlocks the power of seamless collaboration.\n"


def _score(path, *extra):
    return main(["check", str(path), "--no-config", "--format", "json", "--fail-above", "0", *extra])


def test_baseline_silences_known_findings_and_counts_new_ones(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "doc.md"
    doc.write_text(OLD, encoding="utf-8")
    assert _score(doc) == 1  # findings exist, threshold 0
    capsys.readouterr()
    assert main(["check", str(doc), "--no-config", "--update-baseline"]) == 0
    data = json.loads((tmp_path / baseline.DEFAULT_FILE).read_text(encoding="utf-8"))
    assert data["version"] == 1 and "doc.md" in data["files"]
    capsys.readouterr()
    assert _score(doc, "--baseline") == 0  # everything known: nothing counts
    doc.write_text(NEW_LINE + OLD, encoding="utf-8")  # a new line on top shifts every old line
    capsys.readouterr()
    out_code = _score(doc, "--baseline")
    report = json.loads(capsys.readouterr().out)
    assert out_code == 1 and report["score"] > 0
    assert not any("delve" in m["text"].lower() or "leverage" in m["text"].lower() for m in report["matches"])
    assert any("baseline" in w for w in report["warnings"])


def test_a_third_copy_of_a_known_finding_is_new():
    text = "We delve into it.\n" * 2
    report = analyze(text)
    data = baseline.build([("a.md", text, report)], "x", "y")
    bigger = "We delve into it.\n" * 3
    after = baseline.only_new(analyze(bigger), bigger, data, "a.md")
    assert len(after.matches) == 1


def test_missing_or_broken_baseline_file_is_a_clear_error(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    doc = tmp_path / "doc.md"
    doc.write_text(OLD, encoding="utf-8")
    assert main(["check", str(doc), "--no-config", "--baseline"]) == 2
    assert "--update-baseline" in capsys.readouterr().err
    (tmp_path / baseline.DEFAULT_FILE).write_text("{not json", encoding="utf-8")
    assert main(["check", str(doc), "--no-config", "--baseline"]) == 2


def test_folder_baseline_covers_every_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text(OLD, encoding="utf-8")
    (docs / "b.md").write_text(OLD, encoding="utf-8")
    assert main(["check", "docs", "--no-config", "--update-baseline"]) == 0
    data = json.loads((tmp_path / baseline.DEFAULT_FILE).read_text(encoding="utf-8"))
    assert set(data["files"]) == {"docs/a.md", "docs/b.md"}
    capsys.readouterr()
    assert main(["check", "docs", "--no-config", "--baseline", "--fail-above", "0"]) == 0
    (docs / "b.md").write_text(OLD + NEW_LINE, encoding="utf-8")
    assert main(["check", "docs", "--no-config", "--baseline", "--fail-above", "0"]) == 1
