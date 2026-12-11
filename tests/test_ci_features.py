import json
import subprocess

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
