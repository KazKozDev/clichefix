import json

import pytest

from clichefix import analyze, load_config
from clichefix.cli import main
from clichefix.config import ConfigError
from clichefix.modes import detect_mode, mode_scores

DOCS = """# Getting started

Install the tool with `pip install thing`, then run:

```
$ thing --help
```

| flag | meaning |
|---|---|
| `-v` | verbose |

Use `thing init` to create a config.
"""

EMAIL = """Subject: Delayed shipment

Dear Anna,

Thank you for your patience. Your order has been delayed and the shipment will leave on Friday.
Please find the updated invoice attached.

Kind regards,
Tom
"""

FICTION = '''"You came back," she said.

He shrugged and looked at the sea. "I said I would," he replied.

"You said a lot of things," she asked, and he laughed, and she whispered something he did not catch.
'''

SOCIAL = "Just finished my first 10k!!! So proud 🎉🎉 #running #marathon @coach_mike thanks for the push!"

PLAIN = ("The committee reviewed the budget for the coming year and agreed that no major changes were "
         "needed. Members noted that the library would stay open on weekends. ") * 3


@pytest.mark.parametrize(("text", "expected"), [
    (DOCS, "docs"), (EMAIL, "business"), (FICTION, "fiction"), (SOCIAL, "social"), (PLAIN, "general"),
])
def test_detect_mode(text, expected):
    assert detect_mode(text) == expected, mode_scores(text)


def test_chatty_exclamations_alone_are_not_social():
    text = "Great question! Here's a breakdown! I hope this helps! Let me know!"
    assert detect_mode(text) == "general"


def test_empty_and_tiny_texts_are_general():
    assert detect_mode("") == "general"
    assert detect_mode("Hello there.") == "general"


def test_blog_post_with_a_few_headings_is_not_docs():
    post = "# My week\n\nI cooked a lot.\n\n## Monday\n\nSoup.\n\n## Tuesday\n\nMore soup.\n"
    assert detect_mode(post) != "docs"


def test_file_suffix_is_only_a_hint():
    text = "# Notes\n\nSome plain words about a trip.\n\n## Day two\n\nMore words.\n"
    assert detect_mode(text, "trip.md") == "general"
    assert mode_scores(text, "trip.md")["docs"] == 0.0  # no technical cue, so the hint cannot decide


def test_analyze_auto_matches_explicit_mode():
    auto = analyze(DOCS, mode="auto")
    docs = analyze(DOCS, mode="docs")
    assert (auto.mode, auto.mode_detected) == ("docs", True)
    assert auto.score == docs.score
    assert (docs.mode, docs.mode_detected) == ("docs", False)


def test_docs_markers_count_less_under_auto():
    text = "## Benefits\n\n- **Fast:** quick\n- **Safe:** careful\n\nRun `thing` now.\n```\ncode\n```\n"
    assert analyze(text, mode="auto").score <= analyze(text, mode="general").score


def test_cli_auto(tmp_path, capsys):
    f = tmp_path / "t.md"
    f.write_text(DOCS)
    assert main(["check", str(f), "--no-config", "--mode", "auto", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "docs"
    assert main(["check", str(f), "--no-config", "--mode", "auto"]) == 0
    assert "mode: docs (detected)" in capsys.readouterr().out


def test_config_accepts_auto(tmp_path):
    cfg = tmp_path / ".clichefix.toml"
    cfg.write_text('mode = "auto"\n')
    assert load_config(cfg).options()["mode"] == "auto"
    cfg.write_text('mode = "poem"\n')
    with pytest.raises(ConfigError, match="auto"):
        load_config(cfg)
