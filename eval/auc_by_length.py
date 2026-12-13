"""Report clichefix separation split by text length (TODO 11.6).

For the main corpus (dev and holdout separately, from meta.csv) and the targeted
set (dev and holdout folders), print per length bin the human/model counts, AUC,
and flag rates at the mode-correct cut-off. Report only: it chooses nothing.

    python eval/auc_by_length.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evallib import analyze_docs, auc, load_docs

from clichefix.scoring import label_for

BINS = ("<300", "300-450", ">450")


def bin_for(words: int) -> str:
    if words < 300:
        return "<300"
    if words <= 450:
        return "300-450"
    return ">450"


def is_flagged(score: int, mode: str) -> bool:
    """Flagged means noticeable or worse under the mode-correct cut-off."""
    return label_for(score, mode) in ("noticeable", "strong")


def report_set(name: str, corpus: Path, split: str) -> None:
    docs = load_docs(corpus, split=split)
    reports = analyze_docs(docs)
    print(f"== {name} ({len(docs)} texts) ==")
    print(f"{'bin':>8} {'human':>7} {'model':>7} {'AUC':>7} {'hum%':>7} {'mod%':>7}")
    for b in BINS:
        idx = [i for i, r in enumerate(reports) if bin_for(r.words) == b]
        human = [i for i in idx if docs[i].label == "human"]
        model = [i for i in idx if docs[i].label == "llm"]
        a = auc([reports[i].score for i in model], [reports[i].score for i in human])
        hf = sum(1 for i in human if is_flagged(reports[i].score, docs[i].mode)) / max(len(human), 1)
        mf = sum(1 for i in model if is_flagged(reports[i].score, docs[i].mode)) / max(len(model), 1)
        flag = "  SMALL" if min(len(human), len(model)) < 20 else ""
        astr = f"{a:.3f}" if a is not None else "-"
        print(f"{b:>8} {len(human):>7} {len(model):>7} {astr:>7} {hf:>6.0%}{flag:>1} {mf:>6.0%}")
    by_bin = Counter(bin_for(r.words) for r in reports)
    print(f"n per bin: {dict(sorted(by_bin.items()))}")


def main() -> None:
    root = Path(__file__).resolve().parent
    report_set("main dev", root / "corpus", "dev")
    report_set("main holdout", root / "corpus", "holdout")
    report_set("targeted dev", root / "corpus_targeted_dev", "dev")
    report_set("targeted holdout", root / "corpus_targeted_holdout", "holdout")


if __name__ == "__main__":
    main()
