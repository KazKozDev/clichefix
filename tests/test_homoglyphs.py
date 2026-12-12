"""Homoglyph attack: Latin letters swapped for look-alikes from other alphabets (RAID attack list).

The dictionary matches letters, so one swapped `e` used to hide a whole marker. Matching now sees the
text with look-alikes folded back to Latin, offsets unchanged, and a mixed-alphabet word is reported.
"""

from clichefix import analyze
from clichefix.homoglyphs import fold, mixed_alphabet_spans

BASE = ("In today's fast-paced world, we delve into the rich tapestry of ideas. "
        "Moreover, this is a testament to how crucial it is to navigate the landscape. ") * 3
CYRILLIC_E = "е"
ATTACKED = BASE.replace("e", CYRILLIC_E)
HOMOGLYPH_ID = "det-homoglyph"


def _ids(text: str) -> list[str]:
    return sorted(m.marker_id for m in analyze(text).matches if m.marker_id != HOMOGLYPH_ID)


def test_fold_keeps_length_so_offsets_stay_valid():
    folded = fold("d" + CYRILLIC_E + "lve")
    assert folded == "delve" and len(folded) == len("d" + CYRILLIC_E + "lve")


def test_fold_leaves_words_in_one_alphabet_alone():
    assert fold("привет, world") == "привет, world"
    assert fold("Москва is a city") == "Москва is a city"


def test_fold_covers_greek_and_uppercase_look_alikes():
    assert fold("МоRE ΟK") == "MoRE OK"  # Cyrillic М о, Greek Ο


def test_mixed_alphabet_spans_point_at_the_words():
    text = "We d" + CYRILLIC_E + "lve now"
    assert [text[s:e] for s, e in mixed_alphabet_spans(text)] == ["d" + CYRILLIC_E + "lve"]


def test_attacked_text_gives_the_same_markers_as_the_original():
    assert _ids(ATTACKED) == _ids(BASE)
    assert _ids(BASE)  # the template does fire markers


def test_attacked_score_does_not_drop():
    assert analyze(ATTACKED).score >= analyze(BASE).score - 5


def test_word_count_is_not_cut_by_the_attack():
    assert analyze(ATTACKED).words == analyze(BASE).words


def test_offsets_and_text_still_point_at_the_original_characters():
    for m in analyze(ATTACKED).matches:
        assert ATTACKED[m.start:m.end] == m.text


def test_mixed_alphabet_word_is_reported_once_per_word():
    hits = [m for m in analyze(ATTACKED).matches if m.marker_id == HOMOGLYPH_ID]
    assert hits and all(CYRILLIC_E in m.text for m in hits)
    assert not [m for m in analyze(BASE).matches if m.marker_id == HOMOGLYPH_ID]


def test_genuine_cyrillic_text_is_not_reported():
    r = analyze("Москва столица России. " * 30)
    assert not [m for m in r.matches if m.marker_id == HOMOGLYPH_ID]


def test_homoglyphs_inside_code_are_ignored():
    text = "Plain text.\n```\nd" + CYRILLIC_E + "lve\n```\n"
    assert not analyze(text).matches


def test_anti_prompt_names_the_plain_word_not_the_disguised_one():
    from clichefix import antiprompt

    text = "We d" + CYRILLIC_E + "lve into the rich tapestry of ideas."
    prompt = antiprompt.build(analyze(text))
    assert "'delve'" in prompt and CYRILLIC_E not in prompt
