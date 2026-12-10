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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import ROOT, auc, load_docs, mean

from clichefix.detectors import perplexity
from clichefix.detectors._text import prose, words

STATS = ("perplexity", "surprise_std", "top10_share")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--model", default=perplexity.DEFAULT_MODEL, help="model directory or cached name")
    ap.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    ap.add_argument("--csv", type=Path, default=ROOT / "results" / "ppl_stats.csv")
    args = ap.parse_args()

    rows = []
    for d in load_docs(split=args.split):
        clean = prose(d.text)
        if len(words(clean)) < perplexity.MIN_WORDS:
            continue
        s = perplexity.measure(clean, args.model)
        if s is None:
            continue
        rows.append({"file": d.file, "label": d.label, "genre": d.genre, "model": d.model or "human",
                     "variant": d.variant, "tokens": s.tokens, "perplexity": s.perplexity,
                     "surprise_std": s.surprise_std, "top10_share": s.top10_share})
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # direction: low perplexity / low std = model-like, high top10 share = model-like
    sign = {"perplexity": -1, "surprise_std": -1, "top10_share": 1}

    def split(sel, key):
        h = [sign[key] * r[key] for r in rows if r["label"] == "human" and sel(r)]
        m = [sign[key] * r[key] for r in rows if r["label"] == "llm" and sel(r)]
        return h, m

    hum = [r for r in rows if r["label"] == "human"]
    llm = [r for r in rows if r["label"] == "llm"]
    print(f"{len(rows)} texts: {len(hum)} human, {len(llm)} model ({args.split})")
    print("\nmean value / AUC (model = positive)")
    print(f"  {'stat':14s} {'human':>8s} {'model':>8s}  AUC")
    for k in STATS:
        h, m = split(lambda _r: True, k)
        print(f"  {k:14s} {mean([r[k] for r in hum]):8.2f} {mean([r[k] for r in llm]):8.2f}  {auc(m, h):.3f}")
    print("\nAUC by genre")
    for g in sorted({r["genre"] for r in rows}):
        line = []
        for k in STATS:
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
        for k in STATS:
            h = [sign[k] * r[k] for r in hum]
            m = [sign[k] * r[k] for r in llm if r["model"] == name]
            line.append(f"{k} {auc(m, h):.2f}")
        print(f"  {name:10s} " + "   ".join(line))


if __name__ == "__main__":
    main()
