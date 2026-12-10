"""Fit scoring constants and propose marker weights from the corpus. Never edits the dictionary.

    python eval/tune_weights.py [--target-fpr 0.05] [--min-support 5]
    python eval/tune_weights.py --final          # report the chosen constants on the holdout split

Uses the `dev` split only. Steps:
1. Run clichefix once per text and keep the matches and signals.
2. Grid-search SIGNAL_UNIT, DIVERSITY_STEP, REPEAT_STEP (they change the ranking) and SATURATION (it moves
   the scale). Objective: highest true-positive rate at the "noticeable" threshold (40) with the
   human false-positive rate <= target; ties broken by AUC.
3. Per marker: compare hit rates in human and model texts and propose a weight and an evidence grade.
   Results go to eval/results/ (tuned_params.json, marker_suggestions.csv). Apply them by hand in
   tools/build_dictionary.py, then rerun the tests: the dictionary is generated, so nothing is overwritten here.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import math

from evallib import ROOT, analyze_docs, auc, fmt, load_docs, rate_at, split_scores
from run_eval import marker_table

from clichefix import scoring

GRID = {
    "SIGNAL_UNIT": (1.0, 2.0, 3.0, 4.0, 6.0),
    "DIVERSITY_STEP": (0.0, 0.05, 0.1, 0.15),
    "REPEAT_STEP": (0.0, 0.1, 0.15, 0.3),
    "SATURATION": (10.0, 15.0, 20.0, 25.0, 35.0, 50.0, 75.0),
}
THRESHOLD = 40


def rescore(reports, params):
    """Scores for cached reports under other scoring constants."""
    old = {k: getattr(scoring, k) for k in params}
    try:
        for k, v in params.items():
            setattr(scoring, k, v)
        return [scoring.score_matches(r.matches, r.words, r.signals)[0] for r in reports]
    finally:
        for k, v in old.items():
            setattr(scoring, k, v)


def objective(docs, scores, target_fpr):
    human, llm = split_scores(docs, scores)
    fpr, tpr = rate_at(human, THRESHOLD), rate_at(llm, THRESHOLD)
    return (fpr <= target_fpr, tpr, auc(llm, human) or 0.0), fpr, tpr


def search(docs, reports, target_fpr):
    names = list(GRID)
    best = None
    for combo in itertools.product(*GRID.values()):
        params = dict(zip(names, combo, strict=True))
        key, fpr, tpr = objective(docs, rescore(reports, params), target_fpr)
        # prefer constants close to the current ones when the objective ties
        distance = -sum(abs(math.log((params[k] + 1e-9) / (getattr(scoring, k) + 1e-9))) for k in names)
        cand = (key, distance)
        if best is None or cand > best[0]:
            best = (cand, params, fpr, tpr)
    return best[1], best[2], best[3]


def weight_for(lift: float) -> int:
    """lift 2 -> 2, 4 -> 3, 8 -> 4, 16+ -> 5."""
    return max(1, min(5, round(math.log2(max(lift, 1.0)) + 1)))


def suggest(rows, current):
    out = []
    for r in rows:
        cur = current.get(r["id"])
        if cur is None:
            continue  # a detector signal, not a dictionary marker
        weight, evidence = cur
        if r["verdict"] == "confirmed":
            sug_w, action = weight_for(r["lift"]), "keep or raise"
            if evidence == "D":
                action += "; upgrade evidence D -> A (measured here) and lift the cap of 3"
        elif r["verdict"] == "wrong way":
            sug_w, action = 0, "remove or lower to 1: appears as often in human texts"
        else:
            sug_w, action = weight, "keep"
        out.append({**r, "weight": weight, "evidence": evidence, "suggested_weight": sug_w,
                    "action": action})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target-fpr", type=float, default=0.05)
    ap.add_argument("--min-support", type=int, default=5)
    ap.add_argument("--final", action="store_true", help="evaluate the saved constants on holdout")
    args = ap.parse_args(argv)
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    params_file = results / "tuned_params.json"

    if args.final:
        if not params_file.exists():
            raise SystemExit("run tune_weights.py first")
        params = json.loads(params_file.read_text())["params"]
        docs = load_docs(split="holdout")
        scores = rescore(analyze_docs(docs), params)
        human, llm = split_scores(docs, scores)
        print(f"holdout ({len(human)} human, {len(llm)} model) with tuned constants {params}")
        print(f"  false positives {fmt(rate_at(human, THRESHOLD), pct=True)}, "
              f"true positives {fmt(rate_at(llm, THRESHOLD), pct=True)}, AUC {fmt(auc(llm, human), 3)}")
        return 0

    docs = load_docs(split="dev")
    n_h = sum(d.label == "human" for d in docs)
    n_l = len(docs) - n_h
    if n_h < 20 or n_l < 20:
        print(f"warning: only {n_h} human and {n_l} model texts in dev; the fit will be noise "
              "(aim for 70+ of each)")
    reports = analyze_docs(docs)
    _, base_fpr, base_tpr = objective(docs, rescore(reports, {}), args.target_fpr)
    params, fpr, tpr = search(docs, reports, args.target_fpr)
    print(f"current constants: FPR {fmt(base_fpr, pct=True)}, TPR {fmt(base_tpr, pct=True)}")
    print(f"best on dev      : FPR {fmt(fpr, pct=True)}, TPR {fmt(tpr, pct=True)}  {params}")
    params_file.write_text(json.dumps({"params": params, "dev_fpr": fpr, "dev_tpr": tpr,
                                       "n_human": n_h, "n_llm": n_l, "target_fpr": args.target_fpr},
                                      indent=2), encoding="utf-8")

    from clichefix.dictionary import load_markers

    current = {m.id: (m.weight, m.evidence) for m in load_markers()}
    rows = suggest(marker_table(docs, reports, args.min_support), current)
    with (results / "marker_suggestions.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "weight", "evidence", "suggested_weight", "verdict",
                                           "human_docs", "llm_docs", "human_rate", "llm_rate", "lift",
                                           "p_confirm", "action"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    counts = {v: sum(r["verdict"] == v for r in rows) for v in ("confirmed", "wrong way", "unclear", "too few")}
    print(f"markers seen in dev: {len(rows)} {counts}; markers never seen: {len(current) - len(rows)}")
    print(f"wrote {params_file} and {results / 'marker_suggestions.csv'}")
    print("holdout is untouched; run with --final once the constants are settled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
