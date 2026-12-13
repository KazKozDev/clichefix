"""Pure-function tests for eval/wiki_signs.py. No corpus, no network."""

import sys
from pathlib import Path

EVAL = Path(__file__).parent.parent / "eval"
sys.path.insert(0, str(EVAL))

import wiki_signs as w
from error_rules import Trial


def test_patterns_compile():
    for obj in (w.RE_RULE3, w.RE_QUOTES, w.RE_CARET, w.RE_DOI, w.RE_ISBN,
                w.RE_ITNOT, w.RE_MDHEAD, w.RE_EMOJI, w.RE_LINK):
        assert hasattr(obj, "finditer")


def test_rule_of_three():
    assert w.find_rule3("She likes apples, oranges, and pears.")
    assert not w.find_rule3("She likes apples and pears.")
    assert not w.find_rule3("Hi.")
    spans = w.find_rule3("She likes apples, oranges, and pears. Bye.")
    assert spans and all(0 <= a < b <= len("She likes apples, oranges, and pears. Bye.") for a, b in spans)


def test_curly_quotes():
    assert w.FIND["quotes"]("He said “hi”.")
    assert w.FIND["quotes"]("It’s here.")
    assert not w.FIND["quotes"]('He said "hi".')


def test_caret_markers():
    assert w.FIND["caret"]("^ first item\n^ second")
    assert w.FIND["caret"]("a ^ b")
    assert not w.FIND["caret"]("a^b")


def test_doi_shape():
    assert w.FIND["doi"]("see 10.1234/abc-def.1 for details")
    assert not w.FIND["doi"]("see 10.12/abc for details")
    assert not w.FIND["doi"]("version 10.12345 is out")


def test_isbn_checksum():
    assert w.isbn_ok("9780306406157")
    assert not w.isbn_ok("9780306406158")
    assert w.isbn_ok("0306406152")
    assert not w.isbn_ok("0306406153")
    assert w.find_isbn("ISBN 978-0-306-40615-8 junk")
    assert not w.find_isbn("ISBN 978-0-306-40615-7 ok")
    assert not w.find_isbn("no isbn here")


def test_its_not_x():
    assert w.FIND["itnot"]("It's not magic, it's method.")
    assert w.FIND["itnot"]("It's not just about speed, but it's about accuracy.")
    assert not w.FIND["itnot"]("It's not ready. It is late.")


def test_md_headings():
    assert w.FIND["mdhead"]("# Title\ntext")
    assert w.FIND["mdhead"]("text\n### Deep head")
    assert not w.FIND["mdhead"]("#hashtag trend")
    assert not w.FIND["mdhead"]("a # b")


def test_emoji_bullets():
    assert w.FIND["emojibullet"]("- ✅ done")
    assert w.FIND["emojibullet"]("* 😀 smile")
    assert w.FIND["emojibullet"]("  - 🚀 go")
    assert not w.FIND["emojibullet"]("- plain item")
    assert not w.FIND["emojibullet"]("✅ alone")


def test_links_extract():
    assert w.FIND["links"]("see https://example.com/x and http://a.b/c.")
    assert not w.FIND["links"]("no links here")


def test_missing_from_yaml():
    missing = w.missing_check()
    assert missing == set(w.SIGNS), missing


def test_worthy_rule():
    base = Trial(0.80, 7, 68)
    assert w.worthy(base, Trial(0.803, 7, 68))
    assert w.worthy(base, Trial(0.80, 7, 70))
    assert not w.worthy(base, Trial(0.8029, 7, 69))
    assert not w.worthy(base, Trial(0.81, 8, 70))
    assert not w.worthy(base, Trial(None, 7, 68))


def test_span_overlap():
    assert w.overlap_frac([(0, 5)], [(3, 8)]) > 0
    assert w.overlap_frac([(0, 5)], [(5, 8)]) == 0
    assert w.overlap_frac([], [(0, 5)]) == 0


def test_overlap_union_capped():
    assert w.overlap_frac([(0, 10)], [(0, 10), (0, 10)]) == 1.0
    assert w.overlap_frac([(0, 10)], [(0, 5)]) == 0.5


def test_item_hits_keys():
    from new_marker_kinds import tokens
    hits, cats = w.item_hits("Hello world", tokens("Hello world"))
    assert set(hits) == {"stock_frame", "staccato", "scene_opener", "rhetorical_colon",
                         "corrective_pivot", "w:bread", "w:hollow", "w:bakery",
                         "g2:i d", "g2:the rain"}
    assert cats["g2:i d"] == "fiction"
