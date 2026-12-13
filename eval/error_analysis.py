"""Dev-split miss patterns. python eval/error_analysis.py

Prints counts and stops unless they are 119/133. Scores with analyze() in the
genre mode. Flagged: label_for noticeable or strong (fiction 29, else 40).
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evallib import CORPUS, analyze_docs, load_docs

from clichefix.detectors._text import cv, prose, sentences, words
from clichefix.scoring import label_for

EXPECTED_HUMAN = 119
EXPECTED_MODEL = 133
# shortcut: cuts chosen on this dev read, retune on a fresh set before promoting to a marker
SHORT_WORDS = 6
SHORT_SHARE = 0.20
MIN_SENTENCES = 8
EVEN_CV = 0.40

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
_VERB = re.compile(
    r"\b(?:is|are|was|were|been|has|have|had|shows?|showed|emerged|means|requires|"
    r"required|found|revealed|supports?|suggests?|includes?|remains|became|becomes|"
    r"increased|decreased|appears?|seems?|can|could|will|would|makes?|made)\b",
    re.IGNORECASE,
)
_LABEL = re.compile(r"https?://|www\.|\b(?:Figure|Table|Note|Warning|Step)\b", re.IGNORECASE)
_BY = re.compile(
    r"^By\b[^.]{0,40}\b(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\b",
    re.IGNORECASE,
)
_SCENE = re.compile(r"\bthe colou?r of\b|\blearned the name of\b", re.IGNORECASE)
_NOT_BUT = re.compile(r"\bnot\b(?!\s+only\b)[^.]{0,70}?\bbut\b", re.IGNORECASE)
_NOT_JUST = re.compile(r"(?:\bnot\b|n't\b)[^.]{0,80}?\bjust\b", re.IGNORECASE)
_HEDGE = re.compile(
    r"\b(?:may|might|could|perhaps|whether|roughly|likely|appears|seems|seemed|"
    r"cannot|possibly)\b",
    re.IGNORECASE,
)
_PIVOT = re.compile(
    r"\bnot\b[^.]{0,40}\bat all but\b|n't really\b[^.]{0,40}\bjust\b|"
    r"\bdidn't\b[^.]{0,50},\s*just\b",
    re.IGNORECASE,
)


def counts(labels: list[str]) -> tuple[int, int]:
    return sum(x == "human" for x in labels), sum(x == "llm" for x in labels)


def is_flagged(score: int, mode: str) -> bool:
    return label_for(score, mode) in ("noticeable", "strong")


def rate(hits: int, total: int) -> float:
    if total <= 0:
        raise ValueError("total must be positive")
    return hits / total


def has_stock_frame(text: str) -> bool:
    return bool(_ANNOUNCE.search(text) or _PRESS.search(text) or _CLOSER.search(text))


def has_staccato(text: str) -> bool:
    ss = sentences(prose(text))
    if len(ss) < MIN_SENTENCES:
        return False
    short = sum(1 for sent in ss if len(words(sent)) <= SHORT_WORDS)
    return short / len(ss) >= SHORT_SHARE


def has_rhetorical_colon(text: str) -> bool:
    for sent in sentences(prose(text)):
        cleaned = re.sub(r"\d:\d{2}", " ", sent)
        if cleaned.count(":") != 1:
            continue
        left, right = cleaned.split(":", 1)
        if not (4 <= len(words(left)) <= 18 and len(words(right)) >= 8):
            continue
        if _VERB.search(left) and _VERB.search(right) and not _LABEL.search(left):
            return True
    return False


def has_scene_opener(text: str) -> bool:
    ss = sentences(prose(text))
    if ss and _BY.match(ss[0]):
        return True
    return bool(_SCENE.search(text))


def has_not_but(text: str) -> bool:
    return bool(_NOT_BUT.search(prose(text)))


def has_not_just(text: str) -> bool:
    return bool(_NOT_JUST.search(prose(text)))


def has_hedge_stack(text: str) -> bool:
    return any(len(_HEDGE.findall(sent)) >= 2 for sent in sentences(prose(text)))


def has_even_rhythm(text: str) -> bool:
    ss = sentences(prose(text))
    if len(ss) < MIN_SENTENCES:
        return False
    return cv([len(words(sent)) for sent in ss]) < EVEN_CV


def has_corrective_pivot(text: str) -> bool:
    return bool(_PIVOT.search(text))


PATTERNS = (
    ("stock_frame", has_stock_frame),
    ("staccato", has_staccato),
    ("rhetorical_colon", has_rhetorical_colon),
    ("scene_opener", has_scene_opener),
    ("corrective_pivot", has_corrective_pivot),
    ("not_but", has_not_but),
    ("not_just", has_not_just),
    ("hedge_stack", has_hedge_stack),
    ("even_rhythm", has_even_rhythm),
)


def pattern_rows(human_texts: list[str], model_texts: list[str]) -> list[tuple[str, float, float]]:
    rows = []
    for name, fn in PATTERNS:
        rows.append((
            name,
            rate(sum(fn(text) for text in human_texts), len(human_texts)),
            rate(sum(fn(text) for text in model_texts), len(model_texts)),
        ))
    return rows


def candidates(rows: list[tuple[str, float, float]], limit: int = 5) -> list[tuple[str, float]]:
    ranked = sorted(rows, key=lambda row: row[2] - row[1], reverse=True)
    return [(name, model - human) for name, human, model in ranked if model > human][:limit]


def marker_table(
    flagged: list[dict[str, float]], clear: list[dict[str, float]],
) -> list[tuple[str, float, int, int]]:
    points: dict[str, float] = defaultdict(float)
    flagged_hits: dict[str, int] = defaultdict(int)
    clear_hits: dict[str, int] = defaultdict(int)
    for contrib in flagged:
        for key, value in contrib.items():
            if value > 0:
                points[key] += value
                flagged_hits[key] += 1
    for contrib in clear:
        for key, value in contrib.items():
            if value > 0:
                clear_hits[key] += 1
    rows = [(key, round(points[key], 1), flagged_hits[key], clear_hits[key]) for key in points]
    rows.sort(key=lambda row: -row[1])
    return rows


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def main() -> None:
    docs = load_docs(CORPUS, split="dev")
    human_n, model_n = counts([doc.label for doc in docs])
    print(f"COUNTS human={human_n} model={model_n}")
    if (human_n, model_n) != (EXPECTED_HUMAN, EXPECTED_MODEL):
        raise SystemExit("STOP: expected 119 human and 133 model on eval/corpus split=dev")
    reports = analyze_docs(docs)
    flagged_h: list[tuple] = []
    clear_h: list[tuple] = []
    missed: list[tuple] = []
    caught_words: list[int] = []
    for doc, report in zip(docs, reports, strict=True):
        hit = is_flagged(report.score, report.mode)
        if doc.label == "human":
            (flagged_h if hit else clear_h).append((doc, report))
        elif hit:
            caught_words.append(report.words)
        else:
            missed.append((doc, report))
    print(f"flagged_humans={len(flagged_h)} missed_models={len(missed)}")
    print("FLAGGED")
    for doc, report in sorted(flagged_h, key=lambda pair: -pair[1].score):
        print(f"{doc.file} {doc.genre} {report.score} {report.words}")
    print("MARKERS")
    table = marker_table(
        [report.contributions for _, report in flagged_h],
        [report.contributions for _, report in clear_h],
    )
    for key, points, fp_hits, clear_hits in table[:12]:
        print(f"{points:.1f} {fp_hits}/{len(flagged_h)} {clear_hits}/{len(clear_h)} {key}")
    print(
        f"median_words flagged={_median([report.words for _, report in flagged_h])} "
        f"clear={_median([report.words for _, report in clear_h])} "
        f"missed={_median([report.words for _, report in missed])} "
        f"caught={_median(caught_words)}"
    )
    print("MISSED")
    missed.sort(key=lambda pair: (pair[0].genre, pair[1].score, pair[0].file))
    for doc, report in missed:
        print(f"{doc.file} {doc.genre} {report.score} {doc.model} {doc.variant} {report.words}")
    print("PATTERNS")
    rows = pattern_rows(
        [doc.text for doc in docs if doc.label == "human"],
        [doc.text for doc in docs if doc.label == "llm"],
    )
    for name, human_rate, model_rate in sorted(rows, key=lambda row: row[2] - row[1], reverse=True):
        print(f"{model_rate - human_rate:+.3f} {human_rate:.3f} {model_rate:.3f} {name}")
    print("CANDIDATES")
    for name, gap in candidates(rows):
        print(f"{gap:+.3f} {name}")


if __name__ == "__main__":
    main()
