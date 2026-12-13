"""5-fold weight pick for the five dev candidate rules. Dev corpora only.

    python eval/error_rules.py

Batch-worthy, fixed before the fit: out-of-fold AUC >= base+0.005, or at least
3 more model texts flagged, and human flags rise by at most 1.
Each rule is one marker hit. apply_mode scales that weight. Holdout, fresh,
targeted holdout, wp holdout and pool are refused.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from error_analysis import (
    EXPECTED_HUMAN,
    EXPECTED_MODEL,
    counts,
    has_corrective_pivot,
    has_rhetorical_colon,
    has_scene_opener,
    has_staccato,
    has_stock_frame,
    is_flagged,
)
from evallib import CORPUS, auc, load_docs

from clichefix import analyze
from clichefix.models import Match
from clichefix.modes import apply_mode
from clichefix.scoring import score_matches

# Fixed before any out-of-fold number is computed.
AUC_GAIN = 0.005
MODEL_GAIN = 3
HUMAN_RISE = 1
WEIGHTS = (1, 2, 3)
RULES = (
    ("stock_frame", has_stock_frame, "phrasal"),
    ("staccato", has_staccato, "structural"),
    ("scene_opener", has_scene_opener, "fiction"),
    ("rhetorical_colon", has_rhetorical_colon, "structural"),
    ("corrective_pivot", has_corrective_pivot, "phrasal"),
)


@dataclass(frozen=True)
class Trial:
    auc: float | None
    human_flags: int
    model_flags: int


@dataclass(frozen=True)
class Row:
    label: str
    genre: str
    mode: str
    words: int
    base: int
    matches: list
    signals: list
    hits: tuple[int, ...]


def assert_allowed(path: Path) -> Path:
    for part in path.parts:
        if "holdout" in part or part == "pool" or part.startswith("corpus_fresh"):
            raise ValueError(f"refusing {path}")
    return path


def assign_folds(labels: list[str], k: int = 5, seed: int = 0) -> list[int]:
    rng = random.Random(seed)
    folds = [-1] * len(labels)
    for label in ("human", "llm"):
        index = [i for i, lab in enumerate(labels) if lab == label]
        rng.shuffle(index)
        for n, i in enumerate(index):
            folds[i] = n % k
    return folds


def batch_worthy(base: Trial, trial: Trial) -> bool:
    if trial.human_flags > base.human_flags + HUMAN_RISE:
        return False
    if base.auc is None or trial.auc is None:
        return trial.model_flags >= base.model_flags + MODEL_GAIN
    auc_up = trial.auc >= base.auc + AUC_GAIN
    model_up = trial.model_flags >= base.model_flags + MODEL_GAIN
    return auc_up or model_up


def _key(combo: tuple[int, ...], trial: Trial) -> tuple:
    auc_value = -1.0 if trial.auc is None else trial.auc
    return (auc_value, trial.model_flags, -sum(w > 0 for w in combo), -sum(combo))


def _best(options: list[tuple[tuple[int, ...], Trial]]) -> tuple[int, ...]:
    return max(options, key=lambda item: _key(item[0], item[1]))[0]


def pick_weight(options: list[tuple[tuple[int, ...], Trial]], base: Trial) -> tuple[int, ...]:
    """One rule, weight 1, 2 or 3. Human cap, then AUC, then model flags, then lighter."""
    capped = [item for item in options if item[1].human_flags <= base.human_flags + HUMAN_RISE]
    if not capped:
        return min(options, key=lambda item: (sum(item[0]), item[0]))[0]
    return _best(capped)


def pick_combo(options: list[tuple[tuple[int, ...], Trial]], base: Trial) -> tuple[int, ...]:
    """Rules may be off. The all-zero combo stays eligible."""
    capped = [item for item in options if item[1].human_flags <= base.human_flags + HUMAN_RISE]
    if not capped:
        return next(combo for combo, _ in options if sum(combo) == 0)
    return _best(capped)


def evaluate(scores: list[int], labels: list[str], modes: list[str]) -> Trial:
    pos = [float(s) for s, lab in zip(scores, labels, strict=True) if lab == "llm"]
    neg = [float(s) for s, lab in zip(scores, labels, strict=True) if lab == "human"]
    human_flags = sum(
        lab == "human" and is_flagged(s, mode)
        for s, lab, mode in zip(scores, labels, modes, strict=True)
    )
    model_flags = sum(
        lab == "llm" and is_flagged(s, mode)
        for s, lab, mode in zip(scores, labels, modes, strict=True)
    )
    return Trial(auc(pos, neg), human_flags, model_flags)


def _take(values: list, index: list[int]) -> list:
    return [values[i] for i in index]


def cv_apply(
    cache: dict[tuple[int, ...], list[int]], base_scores: list[int], labels: list[str],
    modes: list[str], folds: list[int], combos: list[tuple[int, ...]], *, single: bool,
) -> tuple[list[int], list[tuple[int, ...]]]:
    chosen: list[tuple[int, ...]] = []
    oof = list(base_scores)
    for fold in range(max(folds) + 1):
        train = [i for i, got in enumerate(folds) if got != fold]
        base = evaluate(_take(base_scores, train), _take(labels, train), _take(modes, train))
        options = [
            (combo, evaluate(_take(cache[combo], train), _take(labels, train), _take(modes, train)))
            for combo in combos
        ]
        pick = pick_weight(options, base) if single else pick_combo(options, base)
        chosen.append(pick)
        for i in (i for i, got in enumerate(folds) if got == fold):
            oof[i] = cache[pick][i]
    return oof, chosen


def score_row(row: Row, weights: tuple[int, ...]) -> int:
    extras: list[Match] = []
    for (name, _fn, category), weight, hit in zip(RULES, weights, row.hits, strict=True):
        if hit and weight > 0:
            extras.append(Match(
                f"rule-{name}", category, category, len(extras), len(extras) + 1,
                name, float(weight), "",
            ))
    if not extras:
        return row.base
    scaled = apply_mode(extras, row.mode)
    score, _, _ = score_matches([*row.matches, *scaled], row.words, row.signals)
    return score


def _zeros() -> tuple[int, ...]:
    return tuple(0 for _ in RULES)


def _singles() -> list[tuple[int, int, tuple[int, ...]]]:
    found = []
    for index in range(len(RULES)):
        for weight in WEIGHTS:
            combo = [0] * len(RULES)
            combo[index] = weight
            found.append((index, weight, tuple(combo)))
    return found


def _prepare(docs: list) -> list[Row]:
    rows = []
    for doc in docs:
        report = analyze(doc.text, mode=doc.mode)
        hits = tuple(int(fn(doc.text)) for _name, fn, _cat in RULES)
        rows.append(Row(
            doc.label, doc.genre, report.mode, report.words, report.score,
            report.matches, report.signals, hits,
        ))
    return rows


def _cache(rows: list[Row], combos: list[tuple[int, ...]]) -> dict[tuple[int, ...], list[int]]:
    return {combo: [score_row(row, combo) for row in rows] for combo in combos}


def _fmt(base: Trial, trial: Trial, worthy: bool) -> str:
    delta_auc = None if base.auc is None or trial.auc is None else trial.auc - base.auc
    auc_text = "-" if delta_auc is None else f"{delta_auc:+.4f}"
    return (
        f"auc={trial.auc:.4f} dAUC={auc_text} human={trial.human_flags} "
        f"({trial.human_flags - base.human_flags:+d}) model={trial.model_flags} "
        f"({trial.model_flags - base.model_flags:+d}) worthy={worthy}"
    )


def _rates(docs: list) -> None:
    human = [doc for doc in docs if doc.label == "human"]
    model = [doc for doc in docs if doc.label == "llm"]
    print(f"WP_DEV human={len(human)} model={len(model)} genre={sorted({d.genre for d in docs})}")
    for name, fn, category in RULES:
        h = sum(fn(doc.text) for doc in human)
        m = sum(fn(doc.text) for doc in model)
        print(f"WP_RATE {name} {category} human={h}/{len(human)} model={m}/{len(model)}")


def main() -> None:
    corpus = assert_allowed(CORPUS)
    docs = load_docs(corpus, split="dev")
    human_n, model_n = counts([doc.label for doc in docs])
    print(f"COUNTS human={human_n} model={model_n}")
    if (human_n, model_n) != (EXPECTED_HUMAN, EXPECTED_MODEL):
        raise SystemExit("STOP: expected 119 human and 133 model on eval/corpus split=dev")
    print(
        "BATCH-WORTHY (fixed before the fit): out-of-fold AUC >= base+"
        f"{AUC_GAIN} OR model flags >= base+{MODEL_GAIN}, AND human flags <= base+{HUMAN_RISE}."
    )
    rows = _prepare(docs)
    labels = [row.label for row in rows]
    modes = [row.mode for row in rows]
    folds = assign_folds(labels)
    base_scores = [row.base for row in rows]
    base = evaluate(base_scores, labels, modes)
    print(f"BASE auc={base.auc:.4f} human={base.human_flags} model={base.model_flags}")
    singles = _singles()
    full = list(product((0, *WEIGHTS), repeat=len(RULES)))
    cache = _cache(rows, full)
    for index, (name, _fn, category) in enumerate(RULES):
        combos_i = [combo for got, _w, combo in singles if got == index]
        oof, chosen = cv_apply(cache, base_scores, labels, modes, folds, combos_i, single=True)
        trial = evaluate(oof, labels, modes)
        weights = ",".join(str(sum(combo)) for combo in chosen)
        print(f"RULE {name} {category} folds={weights} {_fmt(base, trial, batch_worthy(base, trial))}")
    oof, chosen = cv_apply(cache, base_scores, labels, modes, folds, full, single=False)
    trial = evaluate(oof, labels, modes)
    print("COMBO " + " | ".join(str(combo) for combo in chosen))
    print(f"COMBO_OOF {_fmt(base, trial, batch_worthy(base, trial))}")
    wp = assert_allowed(Path(__file__).resolve().parent / "corpus_wp_dev")
    _rates(load_docs(wp, split="dev"))


if __name__ == "__main__":
    main()
