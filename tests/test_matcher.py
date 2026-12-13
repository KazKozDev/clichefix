from clichefix import analyze


def test_word_forms_match():
    r = analyze("We delve deeper. She delved. He was delving into it.")
    assert sum(m.marker_id == "lex-delve" for m in r.matches) == 3


def test_code_blocks_are_ignored():
    text = "Plain text.\n```\nlet's delve into it\n```\n"
    assert not analyze(text).matches


def test_offsets_point_at_matched_text():
    text = "Certainly! Here's a summary of what we found."
    r = analyze(text)
    for m in r.matches:
        assert text[m.start:m.end] == m.text


def test_phrase_matches_any_whitespace_run():
    """A multi-word phrase matches across spaces, a line break, or a tab, and the span is the original text."""
    from clichefix.matcher import find_matches
    from clichefix.models import Marker

    marker = Marker(
        id="phr-plays-a-role", category="phrasal", family="inflated-significance",
        kind="phrase", pattern="plays a role", weight=3, evidence="C",
        example="plays a role", explanation_en="stock phrase", suggestion="matters",
    )
    plain = "plays a role"
    base = find_matches(plain, [marker])
    assert len(base) == 1 and base[0].text == "plays a role"
    assert plain[base[0].start:base[0].end] == base[0].text

    for text in ("plays  a role", "plays a\nrole", "plays\ta role"):
        hits = find_matches(text, [marker])
        assert [h.marker_id for h in hits] == ["phr-plays-a-role"]
        assert text[hits[0].start:hits[0].end] == hits[0].text
        assert hits[0].text.split() == ["plays", "a", "role"]
    assert find_matches("plays roles", [marker]) == []


def test_word_forms_cover_british_double_l_and_new_markers():
    from clichefix import analyze

    def ids(text: str) -> set[str]:
        return {m.marker_id for m in analyze(text).matches}

    assert "lex-unravel" in ids("She unravelled the plot.")
    assert "lex-unravel" in ids("He is unraveling it.")
    assert "ton-apologize-confusion" in ids("I apologize for the confusion.")
    assert "str-conclusion-heading" in ids("Intro text.\n\n## Conclusion\n\nDone.")
    assert "str-bottom-line-label" in ids("**The bottom line:** buy it.")


def test_inflection_covers_comparatives_irregulars_and_hyphen_plurals():
    """Forms the plain endings missed, checked with find_matches on the real dictionary."""
    from clichefix.dictionary import load_markers
    from clichefix.matcher import find_matches

    markers = list(load_markers())
    by_id = {m.id: m for m in markers}
    cases = (
        ("lex-weave", "wove"),
        ("lex-weave", "woven"),
        ("lex-weave", "weaving"),
        ("lex-weave", "weaves"),
        ("lex-weave", "weaved"),
        ("lex-profound", "profounder"),
        ("lex-profound", "profoundest"),
        ("lex-profound", "profoundly"),
        ("lex-noteworthy", "noteworthier"),
        ("lex-noteworthy", "noteworthiest"),
        ("lex-noteworthy", "noteworthily"),
        ("lex-game-changer", "game-changers"),
        ("lex-unravel", "unravelled"),
        ("lex-tapestry", "tapestries"),
        ("lex-delve", "delves"),
    )
    for marker_id, form in cases:
        text = f"See {form} here."
        hits = find_matches(text, [by_id[marker_id]])
        assert len(hits) == 1 and hits[0].text.lower() == form and hits[0].marker_id == marker_id

    for marker in markers:
        if marker.kind != "word" and not (marker.kind == "phrase" and len(marker.pattern.split()) == 1):
            continue
        text = f"See {marker.pattern} here."
        hits = find_matches(text, [marker])
        assert len(hits) == 1 and hits[0].text.lower() == marker.pattern.lower()
