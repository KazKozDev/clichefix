"""Dev test for 9 Wikipedia-signs-of-AI-writing candidates. Batch-worthy =
OOF AUC>=base+0.003 or +2 model flags, human rise 0. Dev corpora only.

python eval/wiki_signs.py
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from error_analysis import (
    has_corrective_pivot,
    has_rhetorical_colon,
    has_scene_opener,
    has_staccato,
    has_stock_frame,
)
from error_rules import Trial, assert_allowed, assign_folds, evaluate
from evallib import CORPUS, load_docs
from new_marker_kinds import extra_matches, ngram_hits, tokens

from clichefix import analyze
from clichefix.modes import apply_mode
from clichefix.scoring import score_matches

AUC_GAIN, MODEL_GAIN, HUMAN_RISE, WEIGHTS = 0.003, 2, 0, (1, 2, 3)
ITEM2 = (("stock_frame", has_stock_frame), ("staccato", has_staccato),
         ("scene_opener", has_scene_opener), ("rhetorical_colon", has_rhetorical_colon),
         ("corrective_pivot", has_corrective_pivot))
ITEM3 = {("i", "d"): "g2:i d", ("bread",): "w:bread", ("hollow",): "w:hollow",
         ("the", "rain"): "g2:the rain", ("bakery",): "w:bakery"}
SIGNS = ("rule3", "quotes", "caret", "doi", "isbn", "itnot", "mdhead", "emojibullet", "links")
CATS = {"rule3": "structural", "quotes": "format", "caret": "format", "doi": "technical", "isbn": "technical",
        "itnot": "phrasal", "mdhead": "format", "emojibullet": "format", "links": "technical"}
TELLTALES = {"rule3": ["[^,.]{2,40}"], "quotes": ["[“”"], "caret": ["\\^"],
             "doi": ["10\\."], "isbn": ["isbn"], "itnot": ["not (?:just )?"],
             "mdhead": ["#{1,6}"], "emojibullet": ["Emoji\\]"], "links": ["broken-link"]}


RE_RULE3 = re.compile(r"^([^,.]{2,40}),\s*[^,.]{2,40},\s*(?:and|or)\s+[^,.]{2,40}$")
RE_QUOTES = re.compile("[“”‘’]")
RE_CARET = re.compile(r"(?:^|\s)\^\s", re.MULTILINE)
RE_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
RE_ISBN = re.compile(r"\bISBN(?:-1[03])?:?\s*([0-9][0-9\- ]{8,20}[0-9Xx])", re.IGNORECASE)
RE_ITNOT = re.compile(r"\bit(?:'s| is) not (?:just )?[^.\n]{3,60},?\s*(?:but\s+)?it(?:'s| is)\b", re.IGNORECASE)
RE_MDHEAD = re.compile(r"^#{1,6}[ \t]", re.MULTILINE)
RE_EMOJI = re.compile(r"^[ \t]*[-*][ \t]+([\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF])", re.MULTILINE)
RE_LINK = re.compile(r"https?://[^\s)\]]+")


def find_rule3(text: str) -> list[tuple[int, int]]:
    out, pos = [], 0
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        start = text.find(sent, pos)
        core = sent.strip().rstrip(".?!…")
        if start >= 0 and RE_RULE3.match(core):
            out.append((start, start + len(sent)))
        pos = start + len(sent) if start >= 0 else pos + 1
    return out


def find_spans(pattern: re.Pattern, text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in pattern.finditer(text)]





def isbn_ok(raw: str) -> bool:
    digits = re.sub(r"[^0-9Xx]", "", raw).upper()
    if len(digits) == 10 and digits[:-1].isdigit() and (digits[-1].isdigit() or digits[-1] == "X"):
        vals = [10 if c == "X" else int(c) for c in digits]
        return sum((10 - i) * v for i, v in enumerate(vals)) % 11 == 0
    if len(digits) == 13 and digits.isdigit():
        return sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(digits)) % 10 == 0
    return False


def find_isbn(text: str) -> list[tuple[int, int]]:
    return [(m.start(1), m.end(1)) for m in RE_ISBN.finditer(text) if not isbn_ok(m.group(1))]






FIND: dict[str, Callable[[str], list[tuple[int, int]]]] = {"rule3": find_rule3, "isbn": find_isbn,
        "quotes": partial(find_spans, RE_QUOTES), "caret": partial(find_spans, RE_CARET),
        "doi": partial(find_spans, RE_DOI), "itnot": partial(find_spans, RE_ITNOT),
        "mdhead": partial(find_spans, RE_MDHEAD), "links": partial(find_spans, RE_LINK),
        "emojibullet": partial(find_spans, RE_EMOJI)}
PATTERNS = {"rule3": RE_RULE3.pattern, "quotes": RE_QUOTES.pattern, "caret": RE_CARET.pattern,
            "doi": RE_DOI.pattern, "isbn": RE_ISBN.pattern + " + checksum fail",
            "itnot": RE_ITNOT.pattern, "mdhead": RE_MDHEAD.pattern,
            "emojibullet": RE_EMOJI.pattern, "links": RE_LINK.pattern + " (presence only)"}


def missing_check() -> set[str]:
    """Signs whose telltale is absent from every marker pattern line."""
    base = Path(__file__).resolve().parent.parent / "src" / "clichefix" / "data" / "markers"
    lines = [l for p in base.glob("*.yaml") for l in p.read_text(encoding="utf-8").splitlines()
             if "pattern:" in l]
    return {name for name in SIGNS if not any(t in line for line in lines for t in TELLTALES[name])}


def overlap_frac(a: list[tuple[int, int]], b: list[tuple[int, int]]) -> float:
    total = sum(e - s for s, e in a)
    if not total:
        return 0.0
    clips = sorted((max(s, bs), min(e, be)) for s, e in a for bs, be in b
                   if min(e, be) > max(s, bs))
    merged: list[list[int]] = []
    for s, e in clips:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return sum(e - s for s, e in merged) / total


def worthy(base: Trial, trial: Trial) -> bool:
    if trial.human_flags > base.human_flags + HUMAN_RISE:
        return False
    auc_up = (trial.auc is not None and base.auc is not None
              and trial.auc >= base.auc + AUC_GAIN)
    return auc_up or trial.model_flags >= base.model_flags + MODEL_GAIN


@dataclass
class Row:
    label: str
    genre: str
    mode: str
    words: int
    base: int
    matches: list
    signals: list
    spans: dict[str, list]
    counts: dict[str, int]


def prepare(docs: list) -> list[Row]:
    rows = []
    for doc in docs:
        rep = analyze(doc.text, mode=doc.mode)
        words = tokens(doc.text)
        hits, _cats = item_hits(doc.text, words)
        rows.append(Row(doc.label, doc.genre, doc.mode, rep.words, rep.score,
                        list(rep.matches), list(rep.signals),
                        {name: FIND[name](doc.text) for name in SIGNS}, hits))
    return rows


def rescore(row: Row, weights: dict[str, int], cats: dict[str, str]) -> int:
    extras = []
    for name, weight in weights.items():
        if weight <= 0:
            continue
        count = len(row.spans[name]) if name in row.spans else row.counts.get(name, 0)
        if count:
            extras.extend(extra_matches({name: count}, cats[name], weight))
    if not extras:
        return row.base
    scaled = apply_mode(extras, row.mode)
    score, _, _ = score_matches([*row.matches, *scaled], row.words, row.signals)
    return score


def item_hits(text: str, words: list[str]) -> tuple[dict[str, int], dict[str, str]]:
    hits = {name: int(fn(text)) for name, fn in ITEM2}
    hits.update({f"w:{w}": words.count(w) for w in ("bread", "hollow", "bakery")})
    grams: dict = ngram_hits(words, {("i", "d"), ("the", "rain")})
    hits["g2:i d"] = grams.get(("i", "d"), 0)
    hits["g2:the rain"] = grams.get(("the", "rain"), 0)
    cats = {name: "phrasal" for name, _ in ITEM2}
    cats.update({m: "fiction" for m in ITEM3.values()})
    return hits, cats


def cv_sign(rows: list[Row], labels: list[str], modes: list[str], base_scores: list[int],
            base: Trial, name: str) -> tuple[list[int], list[int], Trial, bool, int]:
    folds = assign_folds(labels)
    cache = {w: [rescore(r, {name: w}, CATS) for r in rows] for w in WEIGHTS}
    oof, picks = list(base_scores), []
    for fold in range(max(folds) + 1):
        tr = [i for i, got in enumerate(folds) if got != fold]
        te = [i for i, got in enumerate(folds) if got == fold]
        b = evaluate([base_scores[i] for i in tr], [labels[i] for i in tr],
                     [modes[i] for i in tr])
        scored = [(w, evaluate([cache[w][i] for i in tr], [labels[i] for i in tr],
                               [modes[i] for i in tr])) for w in WEIGHTS]
        elig = [(w, t) for w, t in scored if t.human_flags <= b.human_flags + HUMAN_RISE]
        pick = max(elig, key=lambda wt: ((wt[1].auc if wt[1].auc is not None else -1.0),
                                         wt[1].model_flags, -wt[0]))[0] if elig else 0
        picks.append(pick)
        for i in te:
            oof[i] = cache[pick][i] if pick else base_scores[i]
    trial = evaluate(oof, labels, modes)
    voted = Counter(p for p in picks if p > 0)
    weight = min(voted, key=lambda w: (-voted[w], w)) if voted else 0
    return oof, picks, trial, worthy(base, trial), weight


def combo_oof(rows: list[Row], labels: list[str], modes: list[str], base_scores: list[int],
              fold_picks: dict[str, list[int]], fixed: dict[str, int],
              fixed_cats: dict[str, str]) -> list[int]:
    folds = assign_folds(labels)
    oof = list(base_scores)
    for fold in range(max(folds) + 1):
        weights = {n: picks[fold] for n, picks in fold_picks.items()}
        weights.update(fixed)
        cats = dict(CATS)
        cats.update(fixed_cats)
        for i, got in enumerate(folds):
            if got == fold and any(weights.values()):
                oof[i] = rescore(rows[i], weights, cats)
    return oof


def rates(rows: list[Row], docs: list, name: str, tag: str) -> None:
    for genre in sorted({r.genre for r in rows}):
        h = [r for r, d in zip(rows, docs, strict=True) if r.label == "human" and r.genre == genre]
        m = [r for r, d in zip(rows, docs, strict=True) if r.label == "llm" and r.genre == genre]
        hh = sum(1 for r in h if r.spans[name])
        mm = sum(1 for r in m if r.spans[name])
        print(f"{tag} {name} {genre}: human {hh}/{len(h)} model {mm}/{len(m)}")


def main() -> None:
    main_docs = load_docs(assert_allowed(CORPUS), split="dev")
    print(f"main dev: human={sum(d.label == 'human' for d in main_docs)} "
          f"model={sum(d.label == 'llm' for d in main_docs)}")
    rows = prepare(main_docs)
    labels = [r.label for r in rows]
    modes = [r.mode for r in rows]
    base_scores = [r.base for r in rows]
    base = evaluate(base_scores, labels, modes)
    print(f"base: auc={base.auc:.4f} human={base.human_flags} model={base.model_flags}")
    print(f"missing-from-yaml: {sorted(missing_check())}")
    for name in SIGNS:
        rates(rows, main_docs, name, "RATE")
    for corpus_name in ("corpus_wp_dev", "corpus_targeted_dev"):
        docs = load_docs(assert_allowed(Path(__file__).resolve().parent / corpus_name), split="dev")
        print(f"{corpus_name}: human={sum(d.label == 'human' for d in docs)} "
              f"model={sum(d.label == 'llm' for d in docs)}")
        other = prepare(docs)
        for name in SIGNS:
            rates(other, docs, name, "INFO")
    results = {}
    for name in SIGNS:
        if name == "links":
            print("SKIP links: needs HTTP status checks, no network in eval")
            continue
        oof, picks, trial, ok, weight = cv_sign(rows, labels, modes, base_scores, base, name)
        results[name] = (oof, picks, trial, ok, weight)
        d_auc = trial.auc - base.auc if trial.auc is not None and base.auc is not None else None
        print(f"CV {name}: picks={picks} voted={weight} oof_auc={trial.auc} "
              f"dAUC={d_auc} human={trial.human_flags} model={trial.model_flags} worthy={ok}")
    good = {n: v for n, v in results.items() if v[3] and v[4] > 0}
    print(f"worthy: {sorted(good)}")
    fold_picks = {n: v[1] for n, v in good.items()}
    combo = combo_oof(rows, labels, modes, base_scores, fold_picks, {}, {})
    combo_trial = evaluate(combo, labels, modes)
    print(f"worthy-together OOF: auc={combo_trial.auc} human={combo_trial.human_flags} "
          f"model={combo_trial.model_flags}")
    fixed, fixed_cats = {}, {}
    for doc in main_docs:
        hits, cats = item_hits(doc.text, tokens(doc.text))
        fixed.update({n: 2 for n, c in hits.items() if c})
        fixed_cats.update(cats)
    full = combo_oof(rows, labels, modes, base_scores, fold_picks, fixed, fixed_cats)
    full_trial = evaluate(full, labels, modes)
    print(f"worthy+items23 OOF: auc={full_trial.auc} human={full_trial.human_flags} "
          f"model={full_trial.model_flags} (items 2+3 fixed at weight 2; item 1 has no frozen list)")
    for a, b in [("rule3", "itnot"), ("mdhead", "emojibullet"), ("quotes", "caret")]:
        if a in good and b in good:
            sa = [s for r in rows for s in r.spans[a]]
            sb = [s for r in rows for s in r.spans[b]]
            print(f"span-overlap {a}x{b}: {overlap_frac(sa, sb):.2f}")
    caught = {n: overlap_frac([s for r in rows for s in r.spans[n]],
                              [(m.start, m.end) for r in rows for m in r.matches])
              for n in good}
    print("already-caught-by-base: " + ", ".join(f"{n}={v:.2f}" for n, v in caught.items()))
    frozen = [(n, PATTERNS[n], good[n][4]) for n in sorted(good)]
    print("frozen: " + "; ".join(f"{n} w={w}" for n, _p, w in frozen))
    for n, pattern, w in frozen:
        print(f"  {n}: /{pattern}/ @w{w}")


if __name__ == "__main__":
    main()
