import json

from clichefix.cli import main

BAD = "We delve into the rich tapestry of ideas, and it is not just a tool, but a game-changer. " * 6
GOOD = "I opened the box and counted the screws. There were twelve screws in the box. The manual was wrong about two of them. " * 4


def test_check_folder_lists_files_worst_first_and_fail_above_uses_the_worst(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    (tmp_path / "bad.txt").write_text(BAD, encoding="utf-8")
    (tmp_path / "sub" / "good.md").write_text(GOOD, encoding="utf-8")
    (tmp_path / "skip.py").write_text("print(1)", encoding="utf-8")
    assert main(["check", str(tmp_path), "--no-config", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == 1
    rows = data["files"]
    assert [r["file"].rsplit("/", 1)[-1] for r in rows] == ["bad.txt", "good.md"]
    assert main(["check", str(tmp_path), "--no-config", "--fail-above", "10"]) == 1


def test_check_folder_without_text_files_and_with_file_only_flags(tmp_path, capsys):
    assert main(["check", str(tmp_path), "--no-config"]) == 2
    (tmp_path / "a.txt").write_text(GOOD, encoding="utf-8")
    assert main(["check", str(tmp_path), "--no-config", "--fix"]) == 2


def test_diff_reports_what_left_and_the_score_change(tmp_path, capsys):
    old, new = tmp_path / "old.txt", tmp_path / "new.txt"
    old.write_text(BAD, encoding="utf-8")
    new.write_text(GOOD, encoding="utf-8")
    assert main(["diff", str(old), str(new), "--no-config", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["score_new"] < out["score_old"] and "delve" in out["removed"] and out["added"] == {}
    assert main(["diff", str(old), str(old), "--no-config"]) == 0
    assert "No change" in capsys.readouterr().out
    assert main(["diff", str(old), str(tmp_path / "missing.txt"), "--no-config"]) == 2


def test_several_files_as_pre_commit_passes_them(tmp_path, capsys):
    bad, good, note = tmp_path / "bad.txt", tmp_path / "good.md", tmp_path / "notes.log"
    bad.write_text(BAD, encoding="utf-8")
    good.write_text(GOOD, encoding="utf-8")
    note.write_text(GOOD, encoding="utf-8")  # a file named explicitly is checked whatever its suffix
    assert main(["check", str(good), str(bad), str(note), "--no-config", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)["files"]
    assert [r["file"].rsplit("/", 1)[-1] for r in rows] == ["good.md", "bad.txt", "notes.log"]
    assert main(["check", str(good), str(bad), "--no-config", "--fail-above", "10"]) == 1
    assert main(["check", str(good), str(bad), "--no-config", "--fix"]) == 2
    assert main(["check", str(good), str(tmp_path / "missing.txt"), "--no-config"]) == 2
