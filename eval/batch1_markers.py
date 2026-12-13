"""Marker hits for batch 1. Patterns stay in the modules that measured them."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

import error_analysis as ea
import error_rules
import new_marker_kinds as kinds
import numpy as np
import wiki_signs
import wp_fiction_markers as wfm
from batch1_frozen import FICTION_KEYS, PUBLISHED_RULE_WEIGHTS

from clichefix.detectors.structure import TRIAD, is_rhetorical_triad

_KINDS = ("phrase", "fiction", "rule", "word", "span")


@dataclass
class Hit:
    id: str
    category: str
    weight: int
    start: int
    end: int
    group: str


@dataclass
class Prepared:
    label: str
    genre: str
    mode: str
    words: int
    base: int
    matches: list
    signals: list
    text: str
    doc: object
    hits: list


def keep_one(hits: list[Hit]) -> tuple[list[Hit], list[tuple[Hit, str]]]:
    """Overlapping spans keep the longer one, then the higher weight, then the id."""

    def length(hit: Hit) -> int:
        return -1 if hit.start < 0 else hit.end - hit.start

    kept: list[Hit] = []
    dropped: list[tuple[Hit, str]] = []
    for hit in sorted(hits, key=lambda item: (-length(item), -item.weight, item.id)):
        blocker = next((prev for prev in kept if _overlap(hit, prev)), None)
        if blocker is None:
            kept.append(hit)
        else:
            dropped.append((hit, blocker.id))
    return kept, dropped


def _overlap(left: Hit, right: Hit) -> bool:
    if left.start < 0 or right.start < 0:
        return False
    return left.start < right.end and right.start < left.end


def _slop_tokens(text: str) -> list[tuple[str, int, int]]:
    normalized = text.replace("\u2019", "'").replace("\u2018", "'")
    words = []
    for match in kinds._TOKEN.finditer(normalized):
        word = match.group().lower()
        words.append((word if kinds._WORD.fullmatch(word) else "\x00", match.start(), match.end()))
    return words


def phrase_hits(text: str, grams: set[tuple[str, ...]], prefix: str, category: str,
                weight: int, group: str) -> list[Hit]:
    words = _slop_tokens(text)
    hits = []
    for size in (2, 3):
        for index in range(max(len(words) - size + 1, 0)):
            window = words[index:index + size]
            gram = tuple(tok for tok, _, _ in window)
            if gram not in grams:
                continue
            hits.append(Hit(prefix + " ".join(gram), category, weight,
                            window[0][1], window[-1][2], group))
    return hits


def _fiction_tokens(text: str) -> list[tuple[str, int, int]]:
    raw = []
    for match in re.finditer(r"[A-Za-z']+|[0-9]+", text.lower()):
        tok = match.group()
        raw.append((tok if wfm._WORD.fullmatch(tok) else "\x00", match.start(), match.end()))
    return raw


def fiction_hits(text: str, keys, weight: int) -> list[Hit]:
    raw = _fiction_tokens(text)
    wanted = set(keys)
    hits = []
    for tok, start, end in raw:
        key = f"w:{tok}"
        if tok != "\x00" and key in wanted:
            hits.append(Hit(key, "fiction", weight, start, end, "fiction"))
    for size, prefix in ((2, "g2"), (3, "g3")):
        for index in range(max(len(raw) - size + 1, 0)):
            window = raw[index:index + size]
            if any(tok == "\x00" for tok, _, _ in window):
                continue
            key = prefix + ":" + " ".join(tok for tok, _, _ in window)
            if key in wanted:
                hits.append(Hit(key, "fiction", weight, window[0][1], window[-1][2], "fiction"))
    return hits


def rule_pattern(name: str) -> str:
    if name == "stock_frame":
        return " | ".join(pat.pattern for pat in (ea._ANNOUNCE, ea._PRESS, ea._CLOSER))
    if name == "scene_opener":
        return ea._BY.pattern + " | " + ea._SCENE.pattern
    if name == "corrective_pivot":
        return ea._PIVOT.pattern
    if name == "rhetorical_colon":
        return "one colon; left 4-18 words; right >= 8 words; both sides a verb; left is not a label"
    if name == "staccato":
        return (f">= {ea.MIN_SENTENCES} sentences and >= {ea.SHORT_SHARE} of them "
                f"have <= {ea.SHORT_WORDS} words")
    raise KeyError(name)


def _rule_span(name: str, text: str) -> tuple[int, int]:
    if name == "stock_frame":
        found = [match for pat in (ea._ANNOUNCE, ea._PRESS, ea._CLOSER)
                 if (match := pat.search(text))]
        if not found:
            return -1, -1
        first = min(found, key=lambda match: match.start())
        return first.start(), first.end()
    if name == "corrective_pivot" and (match := ea._PIVOT.search(text)):
        return match.start(), match.end()
    if name == "scene_opener" and (match := ea._SCENE.search(text)):
        return match.start(), match.end()
    return -1, -1


def rule_hit(name: str, text: str, weight: int) -> Hit | None:
    fn, category = _rule_meta()[name]
    if weight <= 0 or not fn(text):
        return None
    start, end = _rule_span(name, text)
    return Hit(f"rule-{name}", category, weight, start, end, "rule")


def _rule_meta() -> dict:
    return {name: (fn, category) for name, fn, category in error_rules.RULES}


def proposed_markers() -> list[dict]:
    markers = []
    for gram in wfm.SLOP11:
        pattern = " ".join(gram)
        markers.append({"id": "slop:" + pattern, "kind": "phrase", "pattern": pattern,
                        "category": "phrasal", "weight": 2, "group": "slop"})
    for name, _fn, category in error_rules.RULES:
        markers.append({"id": f"rule-{name}", "kind": "rule", "name": name,
                        "pattern": rule_pattern(name), "category": category,
                        "weight": PUBLISHED_RULE_WEIGHTS[name], "group": "rule"})
    for key in FICTION_KEYS:
        markers.append({"id": key, "kind": "fiction", "pattern": key.split(":", 1)[1],
                        "category": "fiction", "weight": 2, "group": "fiction"})
    markers.append({"id": "rule3", "kind": "span", "pattern": wiki_signs.RE_RULE3.pattern,
                    "category": "structural", "weight": 3, "group": "wiki"})
    return markers


def hits_from_markers(text: str, markers: list[dict]) -> list[Hit]:
    hits: list[Hit] = []
    phrases: dict[tuple, set] = {}
    fiction: dict[int, list[str]] = {}
    for marker in markers:
        kind = marker["kind"]
        weight = int(marker["weight"])
        if kind == "phrase":
            prefix = marker["id"][:-len(marker["pattern"])]
            key = (prefix, marker["category"], weight, marker.get("group", "phrase"))
            phrases.setdefault(key, set()).add(tuple(marker["pattern"].split()))
        elif kind == "fiction":
            fiction.setdefault(weight, []).append(marker["id"])
        elif kind == "word":
            hits.extend(_word_hits(text, marker))
        elif kind == "rule":
            if rule_pattern(marker["name"]) != marker["pattern"]:
                raise SystemExit(f"refusing: {marker['id']} pattern drifted")
            hit = rule_hit(marker["name"], text, weight)
            if hit is not None:
                hits.append(hit)
        elif kind == "span":
            hits.extend(span_hits(text, marker))
        else:
            raise SystemExit(f"unknown marker kind {kind}")
    for (prefix, category, weight, group), grams in phrases.items():
        hits.extend(phrase_hits(text, grams, prefix, category, weight, group))
    for weight, keys in fiction.items():
        hits.extend(fiction_hits(text, keys, weight))
    return hits


def span_hits(text: str, marker: dict) -> list[Hit]:
    """Whole-sentence rule of three. The finder and pattern stay in wiki_signs."""
    if marker.get("id") != "rule3" or marker.get("pattern") != wiki_signs.RE_RULE3.pattern:
        raise SystemExit(f"refusing: {marker.get('id')} is not the frozen rule3 pattern")
    return [Hit(marker["id"], marker["category"], int(marker["weight"]), start, end,
                marker.get("group", "wiki"))
            for start, end in wiki_signs.find_rule3(text)]


def triad_duplicate(pearson: float, jaccard: float, rule3_covered: float, triad_covered: float) -> bool:
    """Same marker only when counts, texts, and spans agree. Fixed before the recount."""
    return pearson >= 0.9 and jaccard >= 0.8 and rule3_covered >= 0.8 and triad_covered >= 0.8


def rule3_vs_triads(rows: list[Prepared]) -> dict:
    rule_n, triad_n = [], []
    docs_r, docs_t = set(), set()
    rule_spans = triad_spans = rule_on_triad = triad_on_rule = 0
    for index, row in enumerate(rows):
        rule = wiki_signs.find_rule3(row.text)
        triad = [(m.start(), m.end()) for m in TRIAD.finditer(row.text)
                 if is_rhetorical_triad(row.text, m)]
        rule_n.append(len(rule))
        triad_n.append(len(triad))
        if rule:
            docs_r.add(index)
        if triad:
            docs_t.add(index)
        rule_spans += len(rule)
        triad_spans += len(triad)
        rule_on_triad += sum(any(_spans_overlap(a, b) for b in triad) for a in rule)
        triad_on_rule += sum(any(_spans_overlap(a, b) for a in rule) for b in triad)
    counts_r, counts_t = np.array(rule_n), np.array(triad_n)
    pearson = float(np.corrcoef(counts_r, counts_t)[0, 1]) if counts_r.std() and counts_t.std() else 0.0
    union = len(docs_r | docs_t)
    jaccard = len(docs_r & docs_t) / union if union else 1.0
    rule_covered = rule_on_triad / rule_spans if rule_spans else 1.0
    triad_covered = triad_on_rule / triad_spans if triad_spans else 1.0
    return {"rule3_docs": len(docs_r), "triad_docs": len(docs_t), "rule3_spans": rule_spans,
            "triad_spans": triad_spans, "pearson": pearson, "jaccard": jaccard,
            "rule3_span_overlap": rule_covered, "triad_span_overlap": triad_covered,
            "duplicate": triad_duplicate(pearson, jaccard, rule_covered, triad_covered)}


def _spans_overlap(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return left[0] < right[1] and right[0] < left[1]


def _word_hits(text: str, marker: dict) -> list[Hit]:
    word = marker["pattern"].lower()
    return [Hit(marker["id"], marker["category"], int(marker["weight"]), start, end,
                marker.get("group", "wiki"))
            for tok, start, end in _slop_tokens(text) if tok == word]


def wiki_proposal(text: str | None) -> list[dict]:
    """Markers in a ```batch1-wiki json fence. No fence means nothing to add."""
    if not text:
        return []
    match = re.search(r"```batch1-wiki\s*\n(.*?)\n```", text, re.DOTALL)
    if not match:
        return []
    payload = json.loads(match.group(1))
    markers = payload.get("markers", [])
    for marker in markers:
        for key in ("id", "kind", "pattern", "category", "weight"):
            if key not in marker:
                raise ValueError(f"wiki marker missing {key}")
        if marker["kind"] not in ("phrase", "word"):
            raise ValueError(f"wiki kind {marker['kind']} is not phrase or word")
        if marker["kind"] == "phrase" and not str(marker["id"]).endswith(str(marker["pattern"])):
            raise ValueError(f"{marker['id']} must end with its pattern")
    return markers


def _marker_ok(marker: dict) -> bool:
    if not isinstance(marker, dict):
        return False
    if marker.get("kind") not in _KINDS or not marker.get("id") or not marker.get("pattern"):
        return False
    if marker.get("category") not in ("lexical", "phrasal", "structural", "format", "tonal", "fiction"):
        return False
    weight = marker.get("weight")
    if isinstance(weight, bool) or not isinstance(weight, int) or weight <= 0:
        return False
    if marker["kind"] == "phrase" and not str(marker["id"]).endswith(str(marker["pattern"])):
        return False
    if marker["kind"] == "rule":
        return rule_pattern(marker.get("name", "")) == marker["pattern"]
    if marker["kind"] == "span":
        return marker.get("id") == "rule3" and marker["pattern"] == wiki_signs.RE_RULE3.pattern
    return True


marker_ok = _marker_ok
