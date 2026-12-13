"""Model paraphrase attack via the local OpenAI-compatible router. HTTP is mocked."""

import hashlib
import json
import sys
import urllib.error
from pathlib import Path

import pytest

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import paraphrase_attack as pa


def test_build_request_has_model_temperature_and_prompt():
    req = pa.build_request("Hello world", model="auto", temperature=0.7)
    assert req["model"] == "auto"
    assert req["temperature"] == 0.7
    assert req["messages"][0]["role"] == "user"
    assert "Hello world" in req["messages"][0]["content"]
    assert "Paraphrase" in req["messages"][0]["content"]


def test_parse_response_returns_text_and_routed_model():
    data = {"choices": [{"message": {"content": "  Reworded text here.  "}}],
            "router": {"provider": "mistral", "model": "codestral-latest"}}
    text, meta = pa.parse_response(data)
    assert text == "Reworded text here."
    assert meta == {"provider": "mistral", "model": "codestral-latest"}


def test_parse_response_missing_choices_raises():
    with pytest.raises(pa.ParaphraseError):
        pa.parse_response({"choices": []})


def test_parse_response_empty_content_raises():
    with pytest.raises(pa.ParaphraseError):
        pa.parse_response({"choices": [{"message": {"content": "   "}}]})


def test_parse_response_error_field_raises():
    with pytest.raises(pa.ParaphraseError):
        pa.parse_response({"error": {"message": "no available candidates"}})


def _boom(*args, **kwargs):
    raise TimeoutError("timed out")


def test_timeout_is_reported_not_swallowed(monkeypatch):
    monkeypatch.setattr(pa.urllib.request, "urlopen", _boom)
    with pytest.raises(pa.ParaphraseError, match="[Tt]imeout|timed out"):
        pa.fetch_paraphrase("Some text here.", model="auto", temperature=0.7, timeout=1)


def test_http_error_reports_status(monkeypatch):
    def fail(*args, **kwargs):
        raise urllib.error.HTTPError("http://x", 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(pa.urllib.request, "urlopen", fail)
    with pytest.raises(pa.ParaphraseError, match="429"):
        pa.fetch_paraphrase("Some text here.", model="auto", temperature=0.7, timeout=1)


def _ok_response(*args, **kwargs):
    class Fake:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "Paraphrased."}}],
                               "router": {"provider": "p", "model": "m"}}).encode()

    return Fake()


def test_success_returns_text_and_meta(monkeypatch):
    monkeypatch.setattr(pa.urllib.request, "urlopen", _ok_response)
    text, meta = pa.fetch_paraphrase("Some text here.", model="auto", temperature=0.7, timeout=5)
    assert text == "Paraphrased."
    assert meta == {"provider": "p", "model": "m"}


class _Doc:
    def __init__(self, genre, model):
        self.genre = genre
        self.model = model


def test_select_texts_stratifies_and_is_deterministic():
    docs = [_Doc(g, m) for g in ("academic", "fiction") for m in ("gpt", "claude") for _ in range(10)]
    first = pa.select_texts(docs, 8, seed=7)
    second = pa.select_texts(docs, 8, seed=7)
    assert [ (d.genre, d.model) for d in first] == [(d.genre, d.model) for d in second]
    assert len(first) == 8
    from collections import Counter
    assert Counter((d.genre, d.model) for d in first) == {("academic", "gpt"): 2, ("academic", "claude"): 2,
                                                         ("fiction", "gpt"): 2, ("fiction", "claude"): 2}


def test_select_texts_does_not_mutate_input():
    docs = [_Doc("academic", "gpt") for _ in range(6)]
    before = list(docs)
    pa.select_texts(docs, 4, seed=1)
    assert docs == before


def test_cache_key_includes_model_temperature_and_prompt():
    assert pa.cache_key("abc", "auto", 0.7) == pa.cache_key("abc", "auto", 0.7)
    assert pa.cache_key("abc", "auto", 0.7) != pa.cache_key("abd", "auto", 0.7)
    assert pa.cache_key("abc", "auto", 0.7) != pa.cache_key("abc", "other", 0.7)
    assert pa.cache_key("abc", "auto", 0.7) != pa.cache_key("abc", "auto", 0.0)
    assert pa.cache_key("abc", "auto", 0.7, prompt="A") != pa.cache_key("abc", "auto", 0.7, prompt="B")
    assert pa.cache_key("abc", "auto", 0.7) != hashlib.sha1(b"abc").hexdigest()


def test_legacy_cache_hits_only_for_auto_at_0_7(tmp_path, monkeypatch):
    text = "Hello corpus"
    legacy = tmp_path / f"{hashlib.sha1(text.encode()).hexdigest()}.json"
    legacy.write_text(json.dumps({
        "text": "OLD", "meta": {"provider": "p", "model": "m"}, "model": "auto",
    }), encoding="utf-8")

    def refuse(*args, **kwargs):
        raise AssertionError("fetched")

    monkeypatch.setattr(pa, "fetch_paraphrase", refuse)
    out, _meta, hit = pa.get_paraphrase(text, "auto", 0.7, tmp_path)
    assert hit and out == "OLD"

    def fetch(*args, **kwargs):
        return "NEW", {"provider": "q", "model": "z"}

    monkeypatch.setattr(pa, "fetch_paraphrase", fetch)
    out, _meta, hit = pa.get_paraphrase(text, "other", 0.0, tmp_path)
    assert not hit and out == "NEW"
    out, _meta, hit = pa.get_paraphrase(text, "auto", 0.3, tmp_path)
    assert not hit and out == "NEW"
    out, _meta, hit = pa.get_paraphrase(text, "auto", 0.7, tmp_path)
    assert hit and out == "OLD"

    legacy.write_text(json.dumps({
        "text": "OTHER", "meta": {"provider": "p", "model": "m"}, "model": "other",
    }), encoding="utf-8")
    out, _meta, hit = pa.get_paraphrase(text, "auto", 0.7, tmp_path)
    assert not hit and out == "NEW"


def test_group_key_names_backend():
    assert pa.group_key({"provider": "mistral", "model": "codestral-latest"}) == "mistral/codestral-latest"
    assert pa.group_key({}) == "None/None"
