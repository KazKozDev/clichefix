import json
import subprocess
from pathlib import Path

import pytest

from clichefix import initcmd
from clichefix.cli import main

BAD = "We delve into the rich tapestry of ideas.\nIt is not just a tool, but a game-changer.\n"
GOOD = "I opened the box and counted the screws. There were twelve.\n"


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                   capture_output=True)


def test_github_format_prints_annotations_with_line_and_column(tmp_path, capsys):
    f = tmp_path / "a.md"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config", "--format", "github"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines and all(x.startswith(("::warning ", "::notice ")) for x in lines)
    first = next(x for x in lines if "delve" in x)
    assert "line=1,col=4" in first and "title=clichefix lex-delve" in first
    assert any("line=2" in x for x in lines)


def test_sarif_is_valid_enough_for_code_scanning(tmp_path, capsys):
    f = tmp_path / "a.md"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config", "--format", "sarif"]) == 0
    log = json.loads(capsys.readouterr().out)
    assert log["version"] == "2.1.0"
    run = log["runs"][0]
    ids = {r["id"] for r in run["tool"]["driver"]["rules"]}
    assert "lex-delve" in ids and all(x["ruleId"] in ids for x in run["results"])
    loc = run["results"][0]["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"].endswith("a.md") and loc["region"]["startLine"] >= 1


def test_formats_work_for_folders_and_json_flag_still_works(tmp_path, capsys):
    (tmp_path / "a.md").write_text(BAD)
    (tmp_path / "b.md").write_text(GOOD)
    assert main(["check", str(tmp_path), "--no-config", "--format", "sarif"]) == 0
    assert len(json.loads(capsys.readouterr().out)["runs"][0]["results"]) >= 3
    assert main(["check", str(tmp_path), "--no-config", "--json"]) == 0
    assert "files" in json.loads(capsys.readouterr().out)


def test_diff_base_scores_only_changed_lines(tmp_path, capsys):
    f = tmp_path / "doc.md"
    f.write_text(BAD)
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    f.write_text(BAD + "Moreover, we leverage a seamless approach.\n")
    assert main(["check", str(f), "--no-config", "--json", "--diff-base", "HEAD"]) == 0
    data = json.loads(capsys.readouterr().out)
    texts = {m["text"].lower() for m in data["matches"]}
    assert "moreover" in texts and "delve" not in texts  # the old line is not counted
    assert data["signals"] == [] and any("changed lines" in w for w in data["warnings"])


def test_diff_base_untracked_file_counts_fully_and_bad_revision_is_an_error(tmp_path, capsys):
    git(tmp_path, "init", "-q", "-b", "main")
    f = tmp_path / "new.md"
    f.write_text(BAD)
    (tmp_path / "x").write_text("x")
    git(tmp_path, "add", "x")
    git(tmp_path, "commit", "-q", "-m", "base")
    assert main(["check", str(f), "--no-config", "--json", "--diff-base", "HEAD"]) == 0
    assert any(m["text"] == "delve" for m in json.loads(capsys.readouterr().out)["matches"])
    assert main(["check", str(f), "--no-config", "--diff-base", "no-such-rev"]) in (0, 2)
    tracked = tmp_path / "t.md"
    tracked.write_text(GOOD)
    git(tmp_path, "add", "t.md")
    git(tmp_path, "commit", "-q", "-m", "t")
    assert main(["check", str(tracked), "--no-config", "--diff-base", "no-such-rev"]) == 2
    assert "git diff" in capsys.readouterr().err


def test_init_writes_config_and_a_refreshable_agent_block(tmp_path, capsys):
    assert main(["init", str(tmp_path)]) == 0
    assert (tmp_path / ".clichefix.toml").exists()
    agents = tmp_path / "AGENTS.md"
    assert initcmd.BEGIN in agents.read_text()
    from clichefix.config import load_config
    assert load_config(tmp_path / ".clichefix.toml").fail_above == 60
    # existing notes survive, a second run changes nothing, remove restores the file
    agents.write_text("# Team notes\n\nBe kind.\n")
    main(["init", str(tmp_path)])
    once = agents.read_text()
    assert once.startswith("# Team notes") and once.count(initcmd.BEGIN) == 1
    main(["init", str(tmp_path)])
    assert agents.read_text() == once
    main(["init", str(tmp_path), "--remove-agents"])
    assert agents.read_text().strip() == "# Team notes\n\nBe kind.".strip()
    assert main(["init", str(tmp_path / "missing")]) == 2


@pytest.mark.parametrize("name", ["CLAUDE.md"])
def test_init_other_agents_file_and_no_agents(tmp_path, name):
    main(["init", str(tmp_path), "--agents-file", name, "--no-agents"])
    assert not (tmp_path / name).exists()
    main(["init", str(tmp_path), "--agents-file", name])
    assert (tmp_path / name).exists() and not (tmp_path / "AGENTS.md").exists()


def test_init_cursor_rule_is_written_refreshed_and_never_overwrites_a_foreign_file(tmp_path):
    assert main(["init", str(tmp_path), "--cursor"]) == 0
    rule = tmp_path / initcmd.CURSOR_RULE_PATH
    text = rule.read_text(encoding="utf-8")
    assert text.startswith("---\ndescription:") and "alwaysApply: false" in text and initcmd.CURSOR_MARK in text
    assert initcmd.write_cursor_rule(tmp_path).endswith("is up to date")
    rule.write_text("my own rule\n", encoding="utf-8")
    assert "kept" in initcmd.write_cursor_rule(tmp_path) and rule.read_text(encoding="utf-8") == "my own rule\n"


def test_pre_commit_hooks_file_is_runnable(tmp_path):
    import shlex

    import yaml

    hooks = yaml.safe_load((Path(__file__).parent.parent / ".pre-commit-hooks.yaml").read_text(encoding="utf-8"))
    hook = next(h for h in hooks if h["id"] == "clichefix")
    assert hook["language"] == "python"
    entry = shlex.split(hook["entry"])
    assert entry[0] == "clichefix" and entry[1] == "check"
    threshold = int(entry[entry.index("--fail-above") + 1]) if "--fail-above" in entry else None
    f = tmp_path / "draft.md"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config", *( ["--fail-above", str(threshold)] if threshold else [])]) == 1
    assert main(["check", str(f), "--no-config", "--fail-above", "100"]) == 0


def test_github_annotations_escape_everything_and_point_at_the_span():
    from types import SimpleNamespace

    from clichefix.report.formats import github_annotations

    text = "ok line\nWe 100% delve: here, now.\r\nthird line"
    start = text.index("delve")
    match = SimpleNamespace(marker_id="lex-delve", category="lexical", family="f", start=start,
                            end=start + 5, text="delve", weight=3.0,
                            explanation_en="stock word: 100% sure\r\nreally", suggestion="use plain: x, y")
    report = SimpleNamespace(matches=[match])
    (line,) = github_annotations("a:b,c.md", text, report)
    assert line.startswith("::warning ")
    assert "file=a%3Ab%2Cc.md" in line
    assert "line=2,col=9" in line
    assert "title=clichefix lex-delve" in line
    assert "100%25 sure%0D%0Areally" in line
    assert "use plain: x, y" in line


def test_diff_github_format_annotates_the_new_file(tmp_path, capsys):
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    old.write_text("I opened the box and counted the screws.\n")
    new.write_text("I opened the box. We delve into it.\n")
    git(tmp_path, "init", "-q", "-b", "main")
    assert main(["diff", str(new.parent / "old.md"), str(new.resolve()), "--no-config", "--format", "github"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("::warning ")
    assert "file=new.md" in lines[0] and f"file={new}" not in lines[0]
    assert "line=1" in lines[0] and "delve" in lines[0]


def test_diff_github_annotates_a_duplicate_added_above_the_old_line(tmp_path, capsys):
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    old.write_text("We delve here.\n")
    new.write_text("We delve now.\nWe delve here.\n")
    assert main(["diff", str(old), str(new), "--no-config", "--format", "github"]) == 0
    out = capsys.readouterr().out
    assert "line=1," in out and "line=2," not in out and "delve" in out


def test_diff_github_move_and_remove_add_print_nothing(tmp_path, capsys):
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    plain = "I opened the box and counted the screws.\n"
    old.write_text("We delve here.\n" + plain)
    new.write_text(plain + "We delve here.\n")
    assert main(["diff", str(old), str(new), "--no-config", "--format", "github"]) == 0
    assert capsys.readouterr().out == ""
    # same finding removed in one place and added in another: not annotated
    new.write_text(plain + "We delve into the topic now.\n")
    assert main(["diff", str(old), str(new), "--no-config", "--format", "github"]) == 0
    assert capsys.readouterr().out == ""


def test_diff_github_empty_prints_nothing_and_exits_zero(tmp_path, capsys):
    old = tmp_path / "old.md"
    new = tmp_path / "new.md"
    old.write_text(BAD)
    new.write_text(BAD)
    assert main(["diff", str(old), str(new), "--no-config", "--format", "github"]) == 0
    assert capsys.readouterr().out == ""


def test_check_github_fail_above_sets_the_exit_code(tmp_path, capsys):
    f = tmp_path / "a.md"
    f.write_text(BAD)
    assert main(["check", str(f), "--no-config", "--format", "github", "--fail-above", "0"]) == 1
    assert "::warning" in capsys.readouterr().out
    assert main(["check", str(f), "--no-config", "--format", "github", "--fail-above", "100"]) == 0


def test_github_paths_are_repo_relative_for_an_absolute_path_and_a_subfolder(tmp_path, capsys, monkeypatch):
    repo = tmp_path / "repo"
    docs = repo / "docs"
    docs.mkdir(parents=True)
    old = docs / "old.md"
    draft = docs / "draft.md"
    old.write_text(GOOD)
    draft.write_text(BAD)
    git(repo, "init", "-q", "-b", "main")
    monkeypatch.chdir(tmp_path)
    assert main(["check", str(draft.resolve()), "--no-config", "--format", "github"]) == 0
    out = capsys.readouterr().out
    assert "file=docs/draft.md" in out and str(draft.resolve()) not in out
    monkeypatch.chdir(docs)
    assert main(["diff", "old.md", "draft.md", "--no-config", "--format", "github"]) == 0
    out = capsys.readouterr().out
    assert "file=docs/draft.md" in out and "file=draft.md" not in out


def test_github_path_outside_a_repo_is_relative_to_cwd(tmp_path, capsys, monkeypatch):
    notes = tmp_path / "notes"
    notes.mkdir()
    f = notes / "a.md"
    f.write_text(BAD)
    monkeypatch.chdir(tmp_path)
    assert main(["check", str(f.resolve()), "--no-config", "--format", "github"]) == 0
    assert "file=notes/a.md" in capsys.readouterr().out


def test_diff_help_says_a_move_is_not_annotated(capsys):
    from clichefix.cli import build_parser
    with pytest.raises(SystemExit) as caught:
        build_parser().parse_args(["diff", "--help"])
    assert caught.value.code == 0
    assert "not annotated" in capsys.readouterr().out
