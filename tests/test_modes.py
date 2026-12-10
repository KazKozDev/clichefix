import pytest

from clichefix import analyze

MD = "## Install\n\nRun **pip install** first.\n\n---\n\n## Use\n\nSee **docs**.\n"


def test_docs_mode_lowers_markdown_weight():
    assert analyze(MD, mode="docs").score < analyze(MD, mode="general").score


def test_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        analyze("text", mode="nope")
