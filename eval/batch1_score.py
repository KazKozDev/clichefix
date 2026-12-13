"""Score a prepared corpus with the shipped cuts or the frozen logistic."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import error_analysis as ea
import error_rules
import new_marker_kinds as kinds
import numpy as np
import second_opinion as so
from batch1_frozen import AUC_MARGIN, MAIN_CAP, WP_CAP
from batch1_markers import Hit, Prepared, hits_from_markers, keep_one
from evallib import auc, load_docs

from clichefix import analyze
from clichefix.dictionary import load_markers
from clichefix.modes import apply_mode
from clichefix.scoring import contributions, score_matches


def human_excess(main_h: int, wp_h: int, main_cap: int = MAIN_CAP, wp_cap: int = WP_CAP) -> int:
    return max(0, main_h - main_cap) + max(0, wp_h - wp_cap)


def choose_drop(current: tuple[int, int], without: dict[str, tuple]) -> str | None:
    """Id to remove. None when `current` human flags are already inside both caps.

    `without` maps an id to (main humans, wp humans, main model flags, main AUC)
    after that marker is removed.
    """
    if human_excess(current[0], current[1]) == 0:
        return None
    return min(without, key=lambda marker: (
        human_excess(without[marker][0], without[marker][1]),
        -without[marker][2], -without[marker][3], marker,
    ))


def pick_scoring(hand_auc: float, logistic_auc: float, logistic_humans: int, wp_humans: int) -> str:
    """Logistic only with an out-of-fold gain of 0.02 and both human caps held."""
    if (logistic_auc >= hand_auc + AUC_MARGIN and logistic_humans <= MAIN_CAP
            and wp_humans <= WP_CAP):
        return "logistic"
    return "hand"


def matches_for(hits: list[Hit]) -> list:
    groups: dict[tuple[str, int], dict[str, int]] = {}
    for hit in hits:
        groups.setdefault((hit.category, hit.weight), {})
        bucket = groups[(hit.category, hit.weight)]
        bucket[hit.id] = bucket.get(hit.id, 0) + 1
    extras = []
    for (category, weight), counts in groups.items():
        extras.extend(kinds.extra_matches(counts, category, weight))
    return extras


def hand_flag(score, mode: str) -> bool:
    return ea.is_flagged(int(score), mode)


def score_rows(rows: list[Prepared], allowed: set[str]) -> tuple[list[int], Counter]:
    scores, dropped = [], Counter()
    for row in rows:
        kept, lost = keep_one([hit for hit in row.hits if hit.id in allowed])
        for hit, keeper in lost:
            dropped[(hit.id, keeper)] += 1
        extras = matches_for(kept)
        if not extras:
            scores.append(row.base)
            continue
        scaled = apply_mode(extras, row.mode)
        score, _, _ = score_matches([*row.matches, *scaled], row.words, row.signals)
        scores.append(score)
    return scores, dropped


def pack(rows: list[Prepared], scores: list, flag_at) -> dict:
    human, model = [], []
    human_flags = model_flags = 0
    for row, score in zip(rows, scores, strict=True):
        flagged = bool(flag_at(score, row.mode))
        if row.label == "human":
            human.append(float(score))
            human_flags += flagged
        elif row.label == "llm":
            model.append(float(score))
            model_flags += flagged
    return {"human_flags": human_flags, "human_n": len(human),
            "model_flags": model_flags, "model_n": len(model), "auc": auc(model, human)}


def genre_packs(rows: list[Prepared], scores: list, flag_at) -> dict:
    genres = sorted({row.genre for row in rows})
    out = {}
    for genre in genres:
        idx = [i for i, row in enumerate(rows) if row.genre == genre]
        out[genre] = pack([rows[i] for i in idx], [scores[i] for i in idx], flag_at)
    return out


def prepare(path: Path) -> list[Prepared]:
    from batch1_slice import refuse_unsealed
    path = error_rules.assert_allowed(Path(path))
    refuse_unsealed(path)
    docs = load_docs(path, split="dev")
    rows = []
    for doc in docs:
        report = analyze(doc.text, mode=doc.mode)
        rows.append(Prepared(
            doc.label, doc.genre, doc.mode, report.words, report.score,
            report.matches, report.signals, doc.text, doc, [],
        ))
    return rows


def cache_hits(rows: list[Prepared], markers: list[dict]) -> None:
    for row in rows:
        row.hits = hits_from_markers(row.text, markers)


def drop_until(main: list[Prepared], wp: list[Prepared], markers: list[dict]):
    active = list(markers)
    log = []
    while True:
        allowed = {marker["id"] for marker in active}
        main_pack = pack(main, score_rows(main, allowed)[0], hand_flag)
        wp_pack = pack(wp, score_rows(wp, allowed)[0], hand_flag)
        if human_excess(main_pack["human_flags"], wp_pack["human_flags"]) == 0:
            return active, log, main_pack, wp_pack
        without = {}
        for marker in active:
            rest = allowed - {marker["id"]}
            trial_main = pack(main, score_rows(main, rest)[0], hand_flag)
            trial_wp = pack(wp, score_rows(wp, rest)[0], hand_flag)
            without[marker["id"]] = (
                trial_main["human_flags"], trial_wp["human_flags"],
                trial_main["model_flags"], trial_main["auc"] if trial_main["auc"] is not None else -1,
            )
        chosen = choose_drop((main_pack["human_flags"], wp_pack["human_flags"]), without)
        if chosen is None:
            return active, log, main_pack, wp_pack
        log.append({"dropped": chosen, "main_before": main_pack["human_flags"],
                    "wp_before": wp_pack["human_flags"], "after": list(without[chosen])})
        active = [marker for marker in active if marker["id"] != chosen]


def feature_matrix(rows: list[Prepared], allowed: set[str], names: list[str] | None = None):
    dictionary_ids = {marker.id for marker in load_markers()}
    values = []
    for row in rows:
        kept, _lost = keep_one([hit for hit in row.hits if hit.id in allowed])
        extras = apply_mode(matches_for(kept), row.mode) if kept else []
        matches = [*row.matches, *extras]
        _score, cats, _density = score_matches(matches, row.words, row.signals)
        report = SimpleNamespace(
            category_scores=cats,
            contributions=contributions(matches, row.words, row.signals),
        )
        values.append(so.features(report, dictionary_ids))
    if names is None:
        names = sorted(set().union(*(row.keys() for row in values)))
    matrix = np.array([[row.get(name, 0.0) for name in names] for row in values], dtype=float)
    return matrix, names


def _dump(obj) -> str:
    def plain(value):
        if isinstance(value, np.generic):
            return value.item()
        raise TypeError(type(value).__name__)

    return json.dumps(obj, default=plain)


def _overlap_counts(dropped: Counter) -> dict[str, int]:
    return {f"{loser} < {keeper}": count for (loser, keeper), count in sorted(dropped.items())}


def _fmt(stats: dict) -> str:
    auc_text = "-" if stats["auc"] is None else f"{stats['auc']:.4f}"
    return (f"{stats['human_flags']}/{stats['human_n']} human, "
            f"{stats['model_flags']}/{stats['model_n']} model, AUC {auc_text}")


def _print_table(title: str, overall: dict, genres: dict) -> None:
    print(f"{title}: {_fmt(overall)}", flush=True)
    for genre, stats in genres.items():
        print(f"  {genre}: {_fmt(stats)}", flush=True)


def logistic_names(frozen: dict) -> list[str]:
    """Column order is the sorted weight names, so a reshuffle of FROZEN does not move a weight."""
    return sorted(frozen["coefficients"]["weights"])


def _logistic_flags(rows: list[Prepared], frozen: dict):
    names = logistic_names(frozen)
    allowed = {marker["id"] for marker in frozen["markers"]}
    matrix, _names = feature_matrix(rows, allowed, names)
    weights = np.array([frozen["coefficients"]["weights"][name] for name in names])
    scores = frozen["coefficients"]["intercept"] + matrix @ weights
    threshold = frozen["cuts"]["threshold"]
    return scores, (lambda score, _mode: score > threshold)

