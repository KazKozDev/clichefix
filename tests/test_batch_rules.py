"""Batch rules must drop a match whose snippet is not a substring of the text.

Sentences are built by joining lines with spaces (`detectors/_text.py:48`),
so a sentence split across lines is not always found verbatim. Previously
`_span` fell back to (0, 1), highlighting the first character instead.
"""

from clichefix.detectors.batch_rules import _match, _span, detect


def test_span_points_at_the_snippet_when_found():
    assert _span("hello world", "world") == (6, 11, "world")
    assert _match("x", "structural", 1.0, "hello world", "world", "why", "fix") is not None


def test_span_is_none_when_the_snippet_is_missing():
    assert _span("hello world", "missing") is None
    assert _span("hello world", "") is None
    assert _match("x", "structural", 1.0, "hello world", "missing", "why", "fix") is None


def test_detect_drops_staccato_built_from_joined_lines():
    joined = " ".join(["Go\nnow."] * 8)
    assert not any(m.marker_id == "rule-staccato" for m in detect(joined))


def test_detect_drops_scene_byline_built_from_joined_lines():
    byline = "By Anna\nSmith in March the lane stayed quiet."
    assert not any(m.marker_id == "rule-scene_opener" for m in detect(byline))
