"""Measure the perplexity statistics on the corpus and report how well each separates human from model.

python eval/ppl_probe.py --model /path/to/gpt2 [--split dev] [--csv eval/results/ppl_stats.csv]

Prints AUC (model texts as the positive class; low perplexity counts as model-like, so the AUC is
computed on the negated value) per statistic, overall and per genre, and per model. Default split is
dev: look at holdout only for the final check.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import perplexity
from evallib import ROOT, analyze_docs, auc, load_docs, mean, rank_sum

from clichefix.detectors._text import prose, words

STATS = ("perplexity", "surprise_std", "top10_share")
# direction: low perplexity / low std / low Binoculars score = model-like, high top10 share = model-like
SIGN = {"perplexity": -1, "surprise_std": -1, "top10_share": 1, "binoculars": -1, "clichefix": 1}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--model", default=None, help="model directory or cached name (default: the observer, else gpt2)")
    ap.add_argument("--observer", help="Binoculars: the model that scores the text (a base model)")
    ap.add_argument("--performer", help="Binoculars: the second model, same tokenizer (an instruct model, or a smaller sibling)")
    ap.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    ap.add_argument("--csv", type=Path, default=ROOT / "results" / "ppl_stats.csv")
    args = ap.parse_args()
    if bool(args.observer) != bool(args.performer):
        ap.error("--observer and --performer go together")
    model = args.model or args.observer or perplexity.DEFAULT_MODEL

    docs = [d for d in load_docs(split=args.split) if len(words(prose(d.text))) >= perplexity.MIN_WORDS]
    clichefix_scores = [r.score for r in analyze_docs(docs)]
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    started = time.monotonic()
    with args.csv.open("w", newline="", encoding="utf-8") as fh:
        writer = None
        for n, (d, score) in enumerate(zip(docs, clichefix_scores, strict=True), 1):
            clean = prose(d.text)
            s = perplexity.measure(clean, model)
            if s is None:
                continue
            row = {"file": d.file, "label": d.label, "genre": d.genre, "model": d.model or "human",
                   "variant": d.variant, "tokens": s.tokens, "perplexity": s.perplexity,
                   "surprise_std": s.surprise_std, "top10_share": s.top10_share, "clichefix": score}
            if args.observer:
                b = perplexity.measure_binoculars(clean, args.observer, args.performer)
                if b is None:
                    continue
                row["binoculars"] = b.score
            rows.append(row)
            if writer is None:
                writer = csv.DictWriter(fh, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            fh.flush()  # a stopped run still leaves its finished rows
            print(f"{n}/{len(docs)} {time.monotonic() - started:.0f}s {d.file}", file=sys.stderr, flush=True)

    sign = SIGN
    stats = STATS + (("binoculars",) if args.observer else ())

    def split(sel, key):
        h = [sign[key] * r[key] for r in rows if r["label"] == "human" and sel(r)]
        m = [sign[key] * r[key] for r in rows if r["label"] == "llm" and sel(r)]
        return h, m

    hum = [r for r in rows if r["label"] == "human"]
    llm = [r for r in rows if r["label"] == "llm"]
    print(f"{len(rows)} texts: {len(hum)} human, {len(llm)} model ({args.split})")
    print("\nmean value / AUC (model = positive)")
    print(f"  {'stat':14s} {'human':>8s} {'model':>8s}  AUC")
    for k in stats:
        h, m = split(lambda _r: True, k)
        print(f"  {k:14s} {mean([r[k] for r in hum]):8.2f} {mean([r[k] for r in llm]):8.2f}  {auc(m, h):.3f}")
    print("\nAUC by genre")
    for g in sorted({r["genre"] for r in rows}):
        line = []
        for k in stats:
            h, m = split(lambda r, g=g: r["genre"] == g, k)
            line.append(f"{k} {auc(m, h):.2f}" if h and m else f"{k} n/a")
        print(f"  {g:10s} " + "   ".join(line))
    print("\nmean perplexity / surprise_std by model")
    for name in sorted({r["model"] for r in rows}):
        sel = [r for r in rows if r["model"] == name]
        print(f"  {name:10s} n={len(sel):3d}  ppl {mean([r['perplexity'] for r in sel]):7.1f}"
              f"  std {mean([r['surprise_std'] for r in sel]):5.2f}  top10 {mean([r['top10_share'] for r in sel]):.2f}")
    print("\nAUC by model vs all human")
    for name in sorted({r["model"] for r in llm}):
        line = []
        for k in stats:
            h = [sign[k] * r[k] for r in hum]
            m = [sign[k] * r[k] for r in llm if r["model"] == name]
            line.append(f"{k} {auc(m, h):.2f}")
        print(f"  {name:10s} " + "   ".join(line))
    report_combined(rows, args.observer is not None)


def report_combined(rows: list[dict], with_binoculars: bool) -> None:
    """AUC of the clichefix score alone and added (sum of ranks, no fitted weights) to each statistic."""
    parts = {"clichefix": [r["clichefix"] for r in rows]}
    for k in ("surprise_std", "perplexity") + (("binoculars",) if with_binoculars else ()):
        parts[k] = [SIGN[k] * r[k] for r in rows]
    columns = {"clichefix": parts["clichefix"]}
    columns.update({f"+{k}": rank_sum(parts["clichefix"], v) for k, v in parts.items() if k != "clichefix"})
    if with_binoculars:
        columns["binoculars"] = parts["binoculars"]

    def column_auc(values: list[float], sel) -> str:
        h = [v for v, r in zip(values, rows, strict=True) if r["label"] == "human" and sel(r)]
        m = [v for v, r in zip(values, rows, strict=True) if r["label"] == "llm" and sel(r)]
        return f"{auc(m, h):.3f}" if h and m else "  n/a"

    print("\nclichefix score alone and added to each statistic (sum of ranks), AUC")
    print("  " + " " * 10 + "".join(f"{name:>14s}" for name in columns))
    print("  " + f"{'all':10s}" + "".join(f"{column_auc(v, lambda _r: True):>14s}" for v in columns.values()))
    for name in sorted({r["model"] for r in rows if r["label"] == "llm"}):
        print("  " + f"{name:10s}" + "".join(f"{column_auc(v, lambda r, n=name: r['model'] in (n, 'human')):>14s}"
                                         for v in columns.values()))


if __name__ == "__main__":
    main()
