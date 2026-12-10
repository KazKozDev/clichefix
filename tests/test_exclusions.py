"""Legitimate technical uses (data/terms_allowlist.yaml and the marker `exclude` field)."""

import pytest

from clichefix import analyze
from clichefix.dictionary import DictionaryError, load_allowlist, load_markers

ALLOWED = [
    ("robust standard errors", "robust"),
    ("a pivotal trial", "pivotal"),
    ("landscape photography", "landscape"),
    ("a leading underscore character", "underscore"),
    ("the Bayeux Tapestry", "tapestry"),
    ("a Bluetooth beacon", "beacon"),
    ("the Old Testament", "testament"),
    ("foster care", "foster"),
    ("financial leverage", "leverage"),
    ("a safety harness", "harness"),
    ("a Kerberos realm", "realm"),
    ("seamless steel pipe", "seamless"),
]


def _texts(text):
    return [m.text.lower() for m in analyze(text, detectors=False).matches]


@pytest.mark.parametrize(("text", "word"), ALLOWED)
def test_allowlisted_context_is_not_flagged(text, word):
    assert word not in _texts(text)


@pytest.mark.parametrize(("text", "word"), ALLOWED)
def test_same_word_outside_context_is_flagged(text, word):
    assert word in _texts(f"This is a {word} approach.")


def test_context_must_cover_the_hit_not_just_sit_nearby():
    hits = _texts("A robust solution, and separately robust standard errors.")
    assert hits == ["robust"]


def test_matching_is_case_insensitive_and_whitespace_tolerant():
    assert "robust" not in _texts("ROBUST   Standard\nErrors")


def test_allowlist_entries_point_to_real_markers():
    ids = {m.id for m in load_markers()}
    assert {marker for marker, _ in load_allowlist()} <= ids


def test_exclude_field_in_custom_dictionary(tmp_path):
    fam = next(iter({m.family for m in load_markers()}))
    (tmp_path / "mine.yaml").write_text(
        f"category: lexical\nmarkers:\n- {{id: x-delta, family: {fam}, kind: word, pattern: delta,"
        " weight: 2, evidence: D, exclude: [delta airlines]}\n", encoding="utf-8")
    markers = load_markers(tmp_path)
    assert next(m for m in markers if m.id == "x-delta").exclude == ("delta airlines",)
    text = "Delta Airlines flew; a delta approach."
    hits = [m.text for m in analyze(text, dictionary_dir=tmp_path, detectors=False).matches]
    assert hits == ["delta"]


def test_exclude_must_contain_the_marker(tmp_path):
    fam = next(iter({m.family for m in load_markers()}))
    (tmp_path / "bad.yaml").write_text(
        f"category: lexical\nmarkers:\n- {{id: x-bad, family: {fam}, kind: word, pattern: delta,"
        " weight: 2, evidence: D, exclude: [unrelated phrase]}\n", encoding="utf-8")
    with pytest.raises(DictionaryError):
        load_markers(tmp_path)
