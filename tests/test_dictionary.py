import pytest

from clichefix.dictionary import DictionaryError, _load_text, load_markers


def test_bundled_dictionary_loads_and_ids_are_unique():
    markers = load_markers()
    assert len(markers) >= 20
    assert len({m.id for m in markers}) == len(markers)


def test_bad_weight_is_rejected():
    bad = """
category: lexical
markers:
  - {id: x, family: f, kind: word, pattern: foo, weight: 9, evidence: A,
     example: e, explanation_en: e}
"""
    with pytest.raises(DictionaryError):
        _load_text(bad, "bad.yaml")


def test_unknown_category_is_rejected():
    with pytest.raises(DictionaryError):
        _load_text("category: nope\nmarkers: []\n", "bad.yaml")


def test_every_family_is_defined_and_has_explanations():
    from clichefix.dictionary import load_families

    families = load_families()
    for m in load_markers():
        assert m.family in families, m.id
        assert m.explanation_en, m.id


def test_every_pattern_compiles_and_matches_its_own_example():
    from clichefix.matcher import find_matches

    for m in load_markers():
        hits = find_matches(m.example, [m])
        assert hits, f"{m.id}: example {m.example!r} is not matched by its own pattern"


def test_d_evidence_markers_are_never_heavy():
    for m in load_markers():
        if m.evidence == "D":
            assert m.weight <= 3, m.id  # unverified markers must not dominate the score


def test_every_marker_has_a_suggestion():
    """A plain replacement, '(delete)', or '(rephrase) ...' with a hint (docs/adding-markers.md)."""
    for m in load_markers():
        assert m.suggestion and m.suggestion.strip(), m.id


def test_suggestion_is_not_the_pattern_itself():
    for m in load_markers():
        if m.kind != "regex":
            assert m.suggestion.strip().lower() != m.pattern.lower(), m.id


def test_rephrase_and_delete_suggestions_are_well_formed():
    for m in load_markers():
        if m.suggestion.startswith("("):
            assert m.suggestion.split(")")[0] in ("(delete", "(rephrase"), m.id
