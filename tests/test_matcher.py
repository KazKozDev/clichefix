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


def test_word_forms_cover_british_double_l_and_new_markers():
    from clichefix import analyze

    ids = lambda s: {m.marker_id for m in analyze(s).matches}
    assert "lex-unravel" in ids("She unravelled the plot.")
    assert "lex-unravel" in ids("He is unraveling it.")
    assert "ton-apologize-confusion" in ids("I apologize for the confusion.")
    assert "str-conclusion-heading" in ids("Intro text.\n\n## Conclusion\n\nDone.")
    assert "str-bottom-line-label" in ids("**The bottom line:** buy it.")


def test_perplexity_normalize_and_no_thresholds_means_no_signal():
    from clichefix.detectors import perplexity

    raw = "## Title\n\n- **Bold** point with [Name] and “curly” — dash [link](http://x.y)"
    assert perplexity.normalize(raw).split() == ["Title", "Bold", "point", "with", "and", '"curly"', "-", "dash", "link"]
    assert perplexity.detect("word " * 300) == []  # no thresholds: never loads a model
