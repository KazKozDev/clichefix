"""Batch-1 rules: staccato, rhetorical colon, corrective pivot, plus the three restored rules.

Each fires at most once, as a match, so its contribution uses the same density
as the frozen logistic columns. A sentence that was built by joining lines is
not always a substring of the text; a match whose snippet cannot be found is
dropped instead of pointing at unrelated text.
"""

from __future__ import annotations

import re

from ..models import Match
from ._text import prose, sentences, words

SHORT_WORDS = 6
SHORT_SHARE = 0.20
MIN_SENTENCES = 8
_VERB = re.compile(
    r"\b(?:is|are|was|were|been|has|have|had|shows?|showed|emerged|means|requires|"
    r"required|found|revealed|supports?|suggests?|includes?|remains|became|becomes|"
    r"increased|decreased|appears?|seems?|can|could|will|would|makes?|made)\b",
    re.IGNORECASE,
)
_LABEL = re.compile(r"https?://|www\.|\b(?:Figure|Table|Note|Warning|Step)\b", re.IGNORECASE)
_PIVOT = re.compile(
    r"\bnot\b[^.]{0,40}\bat all but\b|n't really\b[^.]{0,40}\bjust\b|"
    r"\bdidn't\b[^.]{0,50},\s*just\b",
    re.IGNORECASE,
)
_TIME = re.compile(r"\d:\d{2}")
# Restored from eval/error_analysis.py and eval/wiki_signs.py. Same patterns, weight 3.
_ANNOUNCE = re.compile(
    r"(?:^|[.!?]\s+|\n)(?:This|The) (?:study|paper|release|section|guide|update|"
    r"issue|article|post|document|report)\b[^.]{0,50}?\b(?:examined|examines|adds|"
    r"added|walks|follows|explored|explores|looks at|shows|showed|updates|introduces|"
    r"describes|compares|found)\b",
    re.IGNORECASE | re.MULTILINE,
)
_PRESS = re.compile(
    r"\b(?:today announced|pleased to announce|for immediate release|notes to editors)\b",
    re.IGNORECASE,
)
_CLOSER = re.compile(
    r"\bnow that you\b|\blet['\u2019]s get into it\b|\bfeel the difference\b|"
    r"\bAlso fixed in this release\b|\b(?:First up|Further down,|Next steps)\b|^Keywords\s*:",
    re.IGNORECASE | re.MULTILINE,
)
_BY = re.compile(
    r"^By\b[^.]{0,40}\b(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\b",
    re.IGNORECASE,
)
_SCENE = re.compile(r"\bthe colou?r of\b|\blearned the name of\b", re.IGNORECASE)
_RULE3 = re.compile(r"^([^,.]{2,40}),\s*[^,.]{2,40},\s*(?:and|or)\s+[^,.]{2,40}$")
_RULE3_SPLIT = re.compile(r"(?<=[.!?…])\s+")
_STOCK = (
    "A stock frame (an announcement opening, a press line, or a closer). "
    "From the dev error-rule list. Alone on dev: +8 model, +1 human. Grade C."
)
_SCENE_WHY = (
    "A scene opener: a byline with a month, or a stock phrase such as the colour of. "
    "From the dev error-rule list. Alone on dev: +5 model, +0 human. Grade C."
)
_RULE3_WHY = (
    "A whole sentence that is only a list of three. From the Wikipedia sign list. "
    "Alone on dev: +5 model, +0 human. Grade C. Separate from str-triads."
)


def _span(text: str, snippet: str) -> tuple[int, int, str] | None:
    start = text.find(snippet) if snippet else -1
    if start < 0:
        return None
    return start, start + len(snippet), snippet


def _match(marker_id: str, category: str, weight: float, text: str, snippet: str,
           explanation: str, suggestion: str) -> Match | None:
    span = _span(text, snippet)
    if span is None:
        return None
    start, end, shown = span
    return Match(marker_id, category, "batch-rules", start, end, shown, weight, explanation, suggestion)


def _at(marker_id: str, category: str, weight: float, start: int, end: int, shown: str,
        explanation: str, suggestion: str) -> Match:
    return Match(marker_id, category, "batch-rules", start, end, shown, weight, explanation, suggestion)


def _stock_frame(text: str) -> Match | None:
    found = [hit for pat in (_ANNOUNCE, _PRESS, _CLOSER) if (hit := pat.search(text))]
    if not found:
        return None
    first = min(found, key=lambda hit: hit.start())
    return _at("rule-stock_frame", "phrasal", 3.0, first.start(), first.end(), first.group(0),
               _STOCK, "(rephrase) start on the fact, without the frame")


def _scene_opener(text: str) -> Match | None:
    ss = sentences(text)
    by = _BY.match(ss[0]) if ss else None
    scene = _SCENE.search(text)
    if scene is None and by is None:
        return None
    if scene is not None:
        return _at("rule-scene_opener", "fiction", 3.0, scene.start(), scene.end(), scene.group(0),
                   _SCENE_WHY, "(rephrase) open on the scene, without the stock phrase")
    assert by is not None  # the both-missing branch already returned
    span = _span(text, by.group(0))
    if span is None:
        return None
    start, end, shown = span
    return _at("rule-scene_opener", "fiction", 3.0, start, end, shown, _SCENE_WHY,
               "(rephrase) open on the scene, without the byline")


def _rule3(text: str) -> list[Match]:
    """Whole-sentence rule of three. The finder is eval/wiki_signs.find_rule3."""
    out: list[Match] = []
    pos = 0
    for sent in _RULE3_SPLIT.split(text):
        start = text.find(sent, pos)
        core = sent.strip().rstrip(".?!…")
        if start >= 0 and _RULE3.match(core):
            out.append(_at("rule3", "structural", 3.0, start, start + len(sent), sent,
                           _RULE3_WHY, "(rephrase) do not make the whole sentence a list of three"))
        pos = start + len(sent) if start >= 0 else pos + 1
    return out


def detect(text: str) -> list[Match]:
    clean = prose(text)
    out: list[Match] = []
    ss = sentences(clean)
    if len(ss) >= MIN_SENTENCES:
        short = [sent for sent in ss if len(words(sent)) <= SHORT_WORDS]
    else:
        short = []
    staccato = _match(
        "rule-staccato", "structural", 1.0, clean, short[0],
        "Many very short sentences (at least 8 sentences, and at least a fifth have 6 words or fewer). Grade C.",
        "(rephrase) join some of the short sentences into one",
    ) if short and len(short) / len(ss) >= SHORT_SHARE else None
    if staccato is not None:
        out.append(staccato)
    for sent in ss:
        cleaned = _TIME.sub(" ", sent)
        if cleaned.count(":") != 1:
            continue
        left, right = cleaned.split(":", 1)
        if not (4 <= len(words(left)) <= 18 and len(words(right)) >= 8):
            continue
        qualifies = _VERB.search(left) and _VERB.search(right) and not _LABEL.search(left)
        colon = _match(
            "rule-rhetorical_colon", "structural", 1.0, clean, sent,
            "A sentence split by one colon, with a verb on both sides and a long right-hand part. Grade C.",
            "(rephrase) make it one sentence without the colon",
        ) if qualifies else None
        if colon is not None:
            out.append(colon)
            break
    pivot_hit = _PIVOT.search(clean)
    pivot = _match(
        "rule-corrective_pivot", "phrasal", 3.0, clean, pivot_hit.group(0),
        "A corrective pivot (not ... at all but, or a didn't / not really ... just). Grade C.",
        "(rephrase) say the point once, without the correction",
    ) if pivot_hit else None
    if pivot is not None:
        out.append(pivot)
    if stock := _stock_frame(clean):
        out.append(stock)
    if scene := _scene_opener(clean):
        out.append(scene)
    out.extend(_rule3(clean))
    return out
