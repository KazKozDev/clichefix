"""Score every text in eval/corpus and report how well the score separates human and model text.

    python eval/run_eval.py [--split dev|holdout|all] [--genre G] [--markers] [--json]
                            [--no-detectors] [--threshold 40] [--min-support 5] [--era gpt5] [--grammar] [--mode auto]

Reports: false-positive rate on human texts and true-positive rate on model texts at the label
thresholds (15, 40, 70) with 95% bootstrap intervals; AUC; breakdown by genre, model and variant;
the worst false positives and the missed model texts; with --markers, hit rates per marker.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from evallib import (
    THRESHOLDS,
    analyze_docs,
    auc,
    bootstrap_ci,
    fisher_one_sided,
    fmt,
    load_docs,
    mean,
    rate_at,
    split_scores,
)


def group_stats(docs, scores, threshold):
    human, llm = split_scores(docs, scores)
    return {"n_human": len(human), "n_llm": len(llm),
            "mean_human": mean(human), "mean_llm": mean(llm),
            "fpr": rate_at(human, threshold), "tpr": rate_at(llm, threshold), "auc": auc(llm, human)}


def marker_table(docs, reports, min_support):
    """Share of human and model texts each marker (or signal) appears in, with lift and p-value."""
    n_h = sum(d.label == "human" for d in docs)
    n_l = sum(d.label == "llm" for d in docs)
    hits_h, hits_l = Counter(), Counter()
    for d, r in zip(docs, reports, strict=True):
        ids = {m.marker_id for m in r.matches} | {s.id for s in r.signals if s.weight > 0}
        (hits_h if d.label == "human" else hits_l).update(ids)
    rows = []
    for mid in set(hits_h) | set(hits_l):
        h, l_ = hits_h[mid], hits_l[mid]
        ph, pl = h / n_h if n_h else 0.0, l_ / n_l if n_l else 0.0
        lift = (pl + 0.01) / (ph + 0.01)
        p_up = fisher_one_sided(l_, n_l - l_, h, n_h - h) if n_h and n_l else 1.0
        p_down = fisher_one_sided(h, n_h - h, l_, n_l - l_) if n_h and n_l else 1.0
        if h + l_ < min_support:
            verdict = "too few"
        elif p_up < 0.05 and lift >= 2:
            verdict = "confirmed"
        elif p_down < 0.05 or (lift < 1 and h + l_ >= 2 * min_support):
            verdict = "wrong way"
        else:
            verdict = "unclear"
        rows.append({"id": mid, "human_docs": h, "llm_docs": l_, "human_rate": ph, "llm_rate": pl,
                     "lift": lift, "p_confirm": p_up, "verdict": verdict})
    return sorted(rows, key=lambda r: (-(r["human_docs"] + r["llm_docs"]), r["id"]))


def evaluate(docs, detectors=True, threshold=40, min_support=5, boot=1000, with_markers=False,
             era=None, grammar=False, mode=None):
    reports = analyze_docs(docs, detectors, era, grammar, mode)
    scores = [float(r.score) for r in reports]
    human, llm = split_scores(docs, scores)
    out = {"n_docs": len(docs), "threshold": threshold, "overall": group_stats(docs, scores, threshold),
           "at_thresholds": {}, "by_genre": {}, "by_model": {}, "by_variant": {}, "by_split": {}, "by_writer": {}}
    for t in THRESHOLDS:
        fpr_ci, tpr_ci = bootstrap_ci(human, llm, t, n=boot)
        out["at_thresholds"][t] = {"fpr": rate_at(human, t), "fpr_ci": fpr_ci,
                                   "tpr": rate_at(llm, t), "tpr_ci": tpr_ci}
    for key, name in (("genre", "by_genre"), ("split", "by_split")):
        for g in sorted({getattr(d, key) for d in docs}):
            idx = [i for i, d in enumerate(docs) if getattr(d, key) == g]
            out[name][g] = group_stats([docs[i] for i in idx], [scores[i] for i in idx], threshold)
    for w in sorted({d.writer for d in docs if d.label == "human" and d.writer}):
        sel = [s for d, s in zip(docs, scores, strict=True) if d.label == "human" and d.writer == w]
        out["by_writer"][w] = {"n": len(sel), "mean": mean(sel), "fpr": rate_at(sel, threshold)}
    for key, name in (("model", "by_model"), ("variant", "by_variant")):
        for g in sorted({getattr(d, key) for d in docs if d.label == "llm"}):
            sel = [s for d, s in zip(docs, scores, strict=True) if d.label == "llm" and getattr(d, key) == g]
            out[name][g] = {"n": len(sel), "mean": mean(sel), "tpr": rate_at(sel, threshold)}
    ranked = sorted(zip(docs, reports, scores, strict=True), key=lambda x: x[2])
    out["worst_false_positives"] = [
        {"file": d.file, "score": s, "top": [k for k, _ in Counter(m.marker_id for m in r.matches).most_common(3)]}
        for d, r, s in reversed(ranked) if d.label == "human"][:10]
    out["missed_llm"] = [{"file": d.file, "score": s} for d, _, s in ranked if d.label == "llm"][:10]
    if mode == "auto":  # how often the detected mode is the one the genre calls for
        pairs = Counter((d.mode, r.mode) for d, r in zip(docs, reports, strict=True))
        out["auto_mode"] = {"agreement": sum(n for (want, got), n in pairs.items() if want == got) / len(docs),
                            "pairs": {f"{want}->{got}": n for (want, got), n in sorted(pairs.items())}}
    if with_markers:
        out["markers"] = marker_table(docs, reports, min_support)
    return out


def print_report(res) -> None:
    o = res["overall"]
    print(f"{res['n_docs']} texts: {o['n_human']} human, {o['n_llm']} model | "
          f"mean score human {fmt(o['mean_human'], 1)}, model {fmt(o['mean_llm'], 1)} | AUC {fmt(o['auc'], 3)}")
    print("\nthreshold   false positives (human)      true positives (model)")
    for t, v in res["at_thresholds"].items():
        def cell(rate, ci):
            return f"{fmt(rate, pct=True):>5}" + (f"  [{ci[0] * 100:.0f}-{ci[1] * 100:.0f}%]" if ci else "")
        print(f"  >= {t:<3}    {cell(v['fpr'], v['fpr_ci']):<26} {cell(v['tpr'], v['tpr_ci'])}")
    print(f"\nby genre (threshold {res['threshold']})")
    print(f"  {'genre':10} {'human':>5} {'model':>5} {'mean h':>7} {'mean m':>7} {'FPR':>5} {'TPR':>5} {'AUC':>6}")
    for g, s in res["by_genre"].items():
        print(f"  {g:10} {s['n_human']:5} {s['n_llm']:5} {fmt(s['mean_human'], 1):>7} {fmt(s['mean_llm'], 1):>7} "
              f"{fmt(s['fpr'], pct=True):>5} {fmt(s['tpr'], pct=True):>5} {fmt(s['auc'], 3):>6}")
    if len(res["by_writer"]) > 1:
        print("\nhuman texts by writer (false-positive rate shows who the score is unfair to)")
        for g, s in res["by_writer"].items():
            print(f"  {g:12} n={s['n']:<4} mean {fmt(s['mean'], 1):>5}  FPR {fmt(s['fpr'], pct=True):>5}")
    for title, key in (("model", "by_model"), ("variant", "by_variant")):
        if res[key]:
            print(f"\nmodel texts by {title}")
            for g, s in res[key].items():
                print(f"  {g:12} n={s['n']:<4} mean {fmt(s['mean'], 1):>5}  TPR {fmt(s['tpr'], pct=True):>5}")
    if res["worst_false_positives"]:
        print("\nhighest-scoring human texts")
        for r in res["worst_false_positives"][:5]:
            print(f"  {r['score']:5.0f}  {r['file']}  {', '.join(r['top'])}")
    if res["missed_llm"]:
        print("\nlowest-scoring model texts")
        for r in res["missed_llm"][:5]:
            print(f"  {r['score']:5.0f}  {r['file']}")
    if "auto_mode" in res:
        am = res["auto_mode"]
        print(f"\nauto mode: agrees with the genre's mode on {fmt(am['agreement'], pct=True)} of texts")
        print("  " + ", ".join(f"{k} x{v}" for k, v in am["pairs"].items()))
    if "markers" in res:
        print(f"\nmarkers (share of texts containing it)\n  {'id':36} {'human':>6} {'model':>6} {'lift':>6}  verdict")
        for r in res["markers"][:60]:
            print(f"  {r['id']:36} {fmt(r['human_rate'], pct=True):>6} {fmt(r['llm_rate'], pct=True):>6} "
                  f"{r['lift']:6.1f}  {r['verdict']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--split", choices=("dev", "holdout", "all"), default=None,
                    help="default dev: look at holdout only for the final check; with --corpus the default is all")
    ap.add_argument("--corpus", type=Path, default=None,
                    help="another corpus folder, e.g. eval/corpus_fresh (read once, never tune on it)")
    ap.add_argument("--genre")
    ap.add_argument("--threshold", type=int, default=40)
    ap.add_argument("--no-detectors", action="store_true")
    ap.add_argument("--grammar", action="store_true", help="spaCy grammar signals (needs clichefix[nlp])")
    ap.add_argument("--mode", help="one mode for every text, or auto (reports how often auto picks the genre's mode); "
                                   "default: the mode of each text's genre")
    ap.add_argument("--era", help="score every text with this era (gpt4, gpt4o, gpt5, gpt6); run with and "
                                  "without to see whether era weighting helps")
    ap.add_argument("--markers", action="store_true", help="per-marker hit rates")
    ap.add_argument("--min-support", type=int, default=5)
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap resamples")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    split = args.split or ("all" if args.corpus else "dev")
    docs = load_docs(*([args.corpus] if args.corpus else []), split=split, genre=args.genre)
    if not docs:
        raise SystemExit("no texts selected")
    res = evaluate(docs, detectors=not args.no_detectors, threshold=args.threshold,
                   min_support=args.min_support, boot=args.boot, with_markers=args.markers,
                   era=args.era, grammar=args.grammar, mode=args.mode)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2, default=list))
    else:
        print_report(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
