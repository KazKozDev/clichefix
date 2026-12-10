import os

import pytest

from clichefix import analyze
from clichefix.config import ConfigError, load_config
from clichefix.detectors import classifier

TEXT = "We delve into the rich tapestry of ideas. " * 20


def test_clean_text_strips_markdown_and_html():
    raw = "## Title\n\n- **Bold** [link](http://x.y) <b>tag</b>\n```\ncode\n```"
    assert classifier.clean_text(raw) == "Title Bold link tag"


def test_missing_model_raises_a_clear_error_and_never_downloads(tmp_path):
    with pytest.raises(classifier.ClassifierUnavailable):
        analyze(TEXT, classifier=str(tmp_path / "no-such-model"))


def test_off_by_default_leaves_report_untouched():
    r = analyze(TEXT)
    assert r.ai_likelihood is None and r.classifier_model is None


def test_config_accepts_classifier_key(tmp_path):
    f = tmp_path / ".clichefix.toml"
    f.write_text("classifier = true\n", encoding="utf-8")
    assert load_config(f).options()["classifier"] is True
    f.write_text("classifier = 5\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(f)


@pytest.mark.skipif(not os.environ.get("CLICHEFIX_TEST_CLASSIFIER"), reason="needs a local classifier model folder")
def test_classifier_fills_likelihood_without_changing_score():
    path = os.environ["CLICHEFIX_TEST_CLASSIFIER"]
    base = analyze(TEXT)
    r = analyze(TEXT, classifier=path)
    assert 0.0 <= r.ai_likelihood <= 1.0
    assert r.score == base.score
