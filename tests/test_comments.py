"""--comments: prose in comments and docstrings is checked, code and string literals are not."""

import json

from clichefix import comments
from clichefix.cli import main

PY = '''"""Leverage robust caching to streamline the ever-evolving build pipeline."""
# Copyright 2020 Someone. Licensed under MIT; we delve into everything here.

import os  # noqa
URL = "http://example.com/delve-into-tapestry"  # It is important to note that this seamlessly works


def f():
    """Unlocks the full potential of our rich tapestry of cache keys."""
    delve = "delve"  # plain note
    return delve
'''
JS = '''/* Copyright 2024 Foo. Licensed under MIT. We delve. */
// We delve into the rich tapestry here
const s = "delve into this // not a comment"; /* seamless
 * robust landscape */
const t = `leverage // no`; // fine
'''


def test_python_keeps_only_comments_and_docstrings_with_the_same_offsets():
    out = comments.extract(PY, ".py")
    assert len(out) == len(PY) and out.count("\n") == PY.count("\n")
    assert "Leverage robust caching" in out and "It is important to note" in out and "Unlocks the full potential" in out
    assert "delve into everything" not in out  # license header
    assert "delve-into-tapestry" not in out and 'delve = "delve"' not in out and "noqa" not in out
    assert "plain note" in out


def test_other_languages_skip_strings_and_license_headers():
    out = comments.extract(JS, ".js")
    assert len(out) == len(JS)
    assert "We delve into the rich tapestry" in out and "seamless" in out and "robust landscape" in out and "fine" in out
    assert "not a comment" not in out and "no" not in out.replace("note", "").split("fine")[0].split("landscape")[-1]
    assert "Licensed" not in out


def test_unknown_suffix_is_returned_unchanged():
    assert comments.extract("plain text", ".txt") == "plain text"


def test_cli_scans_a_source_folder_and_never_flags_code(tmp_path, capsys):
    src = tmp_path / "pkg"
    src.mkdir()
    (src / "a.py").write_text(PY * 3, encoding="utf-8")
    (src / "b.js").write_text(JS * 6, encoding="utf-8")
    (src / "notes.md").write_text("We delve into it.\n" * 20, encoding="utf-8")  # not a source file: ignored
    assert main(["check", str(src), "--comments", "--no-config", "--json"]) == 0
    files = {f["file"].rsplit("/", 1)[-1]: f for f in json.loads(capsys.readouterr().out)["files"]}
    assert set(files) == {"a.py", "b.js"}
    flagged = {m["text"].lower() for f in files.values() for m in f["matches"]}
    assert flagged and not any("example.com" in t for t in flagged)
    assert files["a.py"]["mode"] == "docs" and files["a.py"]["signals"] == []


def test_comments_never_edits(tmp_path, capsys):
    f = tmp_path / "a.py"
    f.write_text(PY, encoding="utf-8")
    assert main(["check", str(f), "--comments", "--fix"]) == 2
    assert f.read_text(encoding="utf-8") == PY


def test_a_folder_inside_a_venv_like_path_is_still_scanned(tmp_path):
    inner = tmp_path / "venv" / "lib" / "pkg"
    inner.mkdir(parents=True)
    (inner / "a.py").write_text(PY, encoding="utf-8")
    assert main(["check", str(inner), "--comments", "--no-config", "--json"]) == 0


def test_no_marker_pattern_is_slow_on_long_whitespace_runs():
    """--comments turns code into spaces, so long runs of blanks must not make any pattern backtrack badly."""
    import time

    from clichefix.dictionary import load_markers
    from clichefix.matcher import _regex_for

    inputs = [" " * 20000 + "x", "\n" * 20000 + "x", " \n" * 10000 + "x", "# **" * 5000 + "x", "\t#" * 8000 + "x"]
    markers = load_markers()
    start = time.perf_counter()
    for marker in markers:
        rx = _regex_for(marker)
        for text in inputs:
            list(rx.finditer(text))
    assert time.perf_counter() - start < 15
