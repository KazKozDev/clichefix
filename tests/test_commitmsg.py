"""Checking git commit messages: comments, trailers and generated messages are not the author's words."""

import io
import json

from clichefix import analyze, commitmsg
from clichefix.cli import main

AGENT = """Leverage robust caching to streamline the ever-evolving build pipeline

This commit introduces a comprehensive solution that seamlessly unlocks the full potential of
our CI. It is important to note that we delve into the rich tapestry of cache keys.

# Please enter the commit message for your changes. Lines starting
# with '#' will be ignored, and an empty message aborts the commit.

Co-Authored-By: Some Agent <agent@example.com>
Signed-off-by: A Person <a@example.com>
"""


def test_mask_keeps_offsets_and_hides_comments_and_trailers():
    masked = commitmsg.mask(AGENT)
    assert len(masked) == len(AGENT) and masked.count("\n") == AGENT.count("\n")
    assert "Please enter" not in masked and "Co-Authored-By" not in masked and "Signed-off-by" not in masked
    assert masked.startswith("Leverage robust caching") and "delve into" in masked


def test_scissors_line_hides_the_diff_below_it():
    msg = "Fix the parser so that empty input no longer crashes the whole run of the tool.\n\n" \
          "# ------------------------ >8 ------------------------\ndiff --git a/x b/x\n+ leverage\n"
    assert "leverage" not in commitmsg.mask(msg)


def test_generated_messages_are_blank():
    for first in ('Merge branch "main" into feature', 'Revert "Add the thing"', "fixup! add parser", "squash! add parser"):
        assert commitmsg.mask(first + "\n\nSome body that mentions leverage.\n").strip() == ""


def test_a_message_with_only_one_paragraph_of_trailer_like_text_is_kept():
    assert "Note: this keeps" in commitmsg.mask("Note: this keeps working after the change in the parser\n")


def test_cli_flags_the_agent_message_and_ignores_the_trailers(tmp_path, capsys):
    f = tmp_path / "COMMIT_EDITMSG"
    f.write_text(AGENT, encoding="utf-8")
    assert main(["check", str(f), "--commit-msg", "--no-config", "--json", "--fail-above", "10"]) == 1
    report = json.loads(capsys.readouterr().out)
    texts = " ".join(m["text"].lower() for m in report["matches"])
    assert "delve" in texts and "agent" not in texts
    assert report["warnings"] == []  # long enough for a commit message (20 words), no 150-word warning


def test_short_commit_message_is_allowed_but_warned_below_twenty_words(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("Fix typo in README\n"))
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert main(["check", "--commit-msg", "--no-config", "--json"]) == 0
    assert any("Under 20 words" in w for w in json.loads(capsys.readouterr().out)["warnings"])


def test_api_short_text_words_parameter():
    assert analyze("A short note.", short_text_words=3).warnings == []
    assert analyze("A short note.").warnings
