"""Frozen batch 1. Dev measurement, then one confirmation on a sealed pool slice.

Rule, fixed before the run: slop phrases stay at weight 2, fiction markers at
weight 2, the five error rules at the weights already picked on dev
(stock 3, staccato 1, scene 3, colon 1, pivot 3), and rule3 at weight 3
when it is not the same hits as str-triads. The joint set must not raise
main-dev human flags above 7/119 or wp_dev human flags above 2/80. Drop the
marker whose removal leaves the smallest human-flag excess, then the most model
flags. Logistic scoring is used only when its grouped out-of-fold AUC beats
hand-plus-markers by at least 0.02 and the strict cut (above every training
human) flags at most 7 main-dev humans and at most 2 wp_dev humans. Binoculars
is a second number and never changes the score.

    python eval/batch1.py --dev
    python eval/batch1.py --pool-slice N
    python eval/batch1.py --sealed-set corpus_wp_holdout

Do not pass --pool-slice until the slice is the confirmation set.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import second_opinion as so
from batch1_frozen import (
    AUC_MARGIN,
    CONFIRM_RULE,
    FICTION_KEYS,
    FROZEN,
    MAIN_CAP,
    WP_CAP,
    frozen_complete,
)
from batch1_markers import (
    Hit,
    fiction_hits,
    hits_from_markers,
    keep_one,
    phrase_hits,
    proposed_markers,
    rule3_vs_triads,
    rule_hit,
    span_hits,
    triad_duplicate,
    wiki_proposal,
)
from batch1_score import (
    _dump,
    _fmt,
    _overlap_counts,
    _print_table,
    cache_hits,
    choose_drop,
    drop_until,
    feature_matrix,
    genre_packs,
    hand_flag,
    logistic_names,
    pack,
    pick_scoring,
    prepare,
    score_rows,
)
from batch1_slice import refuse_unsealed, run_pool, run_sealed, slice_corpus, slice_verdict
from evallib import ROOT

__all__ = [
    "AUC_MARGIN",
    "CONFIRM_RULE",
    "FICTION_KEYS",
    "FROZEN",
    "MAIN_CAP",
    "WP_CAP",
    "Hit",
    "choose_drop",
    "fiction_hits",
    "frozen_complete",
    "hits_from_markers",
    "keep_one",
    "logistic_names",
    "phrase_hits",
    "refuse_unsealed",
    "rule_hit",
    "run_pool",
    "run_sealed",
    "slice_corpus",
    "slice_verdict",
    "span_hits",
    "triad_duplicate",
    "wiki_proposal",
]


def measure_dev() -> dict:
    print(__doc__, flush=True)
    print(f"Caps: main human <= {MAIN_CAP}, wp human <= {WP_CAP}. "
          f"Logistic needs OOF AUC gain >= {AUC_MARGIN}.", flush=True)
    markers = proposed_markers()
    main = prepare(ROOT / "corpus")
    wp = prepare(ROOT / "corpus_wp_dev")
    targeted = prepare(ROOT / "corpus_targeted_dev")
    for rows in (main, wp, targeted):
        cache_hits(rows, markers)
    base_main = pack(main, [row.base for row in main], hand_flag)
    base_wp = pack(wp, [row.base for row in wp], hand_flag)
    base_targeted = pack(targeted, [row.base for row in targeted], hand_flag)
    print("BASE main", _fmt(base_main), flush=True)
    _print_table("BASE main genres", base_main, genre_packs(main, [r.base for r in main], hand_flag))
    _print_table("BASE wp", base_wp, genre_packs(wp, [r.base for r in wp], hand_flag))
    _print_table("BASE targeted", base_targeted,
                 genre_packs(targeted, [r.base for r in targeted], hand_flag))
    if (base_main["human_n"], base_main["model_n"], base_main["human_flags"]) != (119, 133, 7):
        raise SystemExit(f"main baseline is not 7/119 and 133 models: {base_main}")
    if (base_wp["human_n"], base_wp["model_n"], base_wp["human_flags"]) != (80, 149, 2):
        raise SystemExit(f"wp baseline is not 2/80 and 149 models: {base_wp}")
    print("TRIADS", _dump(rule3_vs_triads(main)), flush=True)
    full_allowed = {marker["id"] for marker in markers}
    for name, rows in (("main", main), ("wp", wp), ("targeted", targeted)):
        _, overlaps = score_rows(rows, full_allowed)
        print(f"OVERLAPS full {name}", _dump(_overlap_counts(overlaps)), flush=True)
    active, log, main_pack, _wp_pack = drop_until(main, wp, markers)
    allowed = {marker["id"] for marker in active}
    print("DROPPED", _dump(log), flush=True)
    for name, rows in (("main", main), ("wp", wp), ("targeted", targeted)):
        scores, dropped = score_rows(rows, allowed)
        _print_table(f"BATCH {name}", pack(rows, scores, hand_flag), genre_packs(rows, scores, hand_flag))
        print(f"OVERLAPS kept {name}", _dump(_overlap_counts(dropped)), flush=True)
    hand_auc = main_pack["auc"]
    matrix, names = feature_matrix(main, allowed)
    y = np.array([int(row.label == "llm") for row in main])
    stats, _folds = so.evaluate(matrix, y, so.fold_ids([row.doc for row in main]), True)
    intercept, weights = so.fit(matrix, y)
    fitted = intercept + matrix @ weights
    threshold = float(np.max(fitted[y == 0]))
    wp_matrix, _names = feature_matrix(wp, allowed, names)
    wp_scores = intercept + wp_matrix @ weights
    wp_human = int(sum(bool(row.label == "human" and score > threshold)
                      for row, score in zip(wp, wp_scores, strict=True)))
    wp_model = int(sum(bool(row.label == "llm" and score > threshold)
                      for row, score in zip(wp, wp_scores, strict=True)))
    scoring = pick_scoring(float(hand_auc), float(stats["auc"]), int(stats["max_h"]), wp_human)
    print("LOGISTIC", _dump({
        "oof_auc": stats["auc"], "hand_auc": hand_auc, "gain": stats["auc"] - hand_auc,
        "strict_oof_h": stats["max_h"], "strict_oof_m": stats["max_m"],
        "threshold": threshold, "wp_at_threshold_h": wp_human, "wp_at_threshold_m": wp_model,
        "choice": scoring,
    }), flush=True)
    numbers = _binoculars(main)
    print("BINOCULARS", _dump(numbers), flush=True)
    freeze = _freeze_payload(active, log, scoring, threshold, intercept, weights, names, numbers)
    print("FREEZE", _dump(freeze), flush=True)
    return freeze


def _binoculars(rows: list) -> dict:
    values = []
    for row in rows:
        path = so.CACHE / (row.doc.file.split("/")[-1].removesuffix(".txt") + ".json")
        if not path.exists():
            return {"available": False, "changes_score": False}
        values.append(json.loads(path.read_text())["binoculars"])
    column = -np.asarray(values, dtype=float)[:, None]
    y = np.array([int(row.label == "llm") for row in rows])
    stats, _folds = so.evaluate(column, y, so.fold_ids([row.doc for row in rows]), False)
    return {"available": True, "changes_score": False, "auc": stats["auc"],
            "train_budget_h": stats["train_cut_h"], "train_budget_m": stats["train_cut_m"],
            "pooled_h": stats["human"], "pooled_m": stats["model"],
            "observer": "Qwen/Qwen3.5-4B-Base", "performer": "Qwen/Qwen3.5-0.8B-Base"}


def _freeze_payload(active, log, scoring, threshold, intercept, weights, names, numbers) -> dict:
    payload = {
        "complete": True,
        "markers": active,
        "dropped": [item["dropped"] for item in log],
        "scoring": scoring,
        "wiki": [],
        "binoculars": {"changes_score": False, "show": bool(numbers.get("available")),
                       "auc": numbers.get("auc"),
                       "observer": numbers.get("observer"), "performer": numbers.get("performer")},
    }
    if scoring == "hand":
        payload["cuts"] = {"fiction": 29, "other": 40}
        payload["coefficients"] = None
    else:
        payload["cuts"] = {"threshold": threshold}
        payload["coefficients"] = {
            "intercept": intercept,
            "weights": dict(zip(names, weights.tolist(), strict=True)),
        }
    return payload


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Frozen batch 1")
    parser.add_argument("--dev", action="store_true", help="measure on dev corpora and print the freeze")
    parser.add_argument("--pool-slice", type=int, help="score one sealed pool slice once")
    parser.add_argument("--sealed-set", help="score one stage-1 sealed set once")
    parser.add_argument("--wiki-report", type=Path, default=None,
                        help="optional wiki report; omitted means trust FROZEN only")
    args = parser.parse_args(argv)
    if args.pool_slice is not None and args.sealed_set:
        raise SystemExit("pass only one of --pool-slice and --sealed-set")
    if args.pool_slice is not None:
        run_pool(args.pool_slice, wiki_path=args.wiki_report)
        return
    if args.sealed_set:
        run_sealed(args.sealed_set, wiki_path=args.wiki_report)
        return
    if args.dev:
        measure_dev()
        return
    raise SystemExit("pass --dev, --pool-slice N, or --sealed-set FOLDER")


if __name__ == "__main__":
    main()

