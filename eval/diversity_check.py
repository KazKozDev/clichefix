"""Would a diversity step of 0.0 beat the live 0.1? Report only, no src changes.

    python eval/diversity_check.py

Prints main-corpus dev and holdout separately. Dev is rescored at 0.0, 0.05
and 0.1. Holdout is printed only at the live step 0.1; the extra step 0.05
is a dev probe. Decision stays 0.1. Holdout numbers do not choose a step.
Flags are noticeable or worse at the mode-correct cut-off (29 for fiction,
40 otherwise).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evallib import CORPUS, analyze_docs, auc, load_docs, mean

from clichefix.scoring import SATURATION, _accumulate, label_for

DECISION = 0.1
DEV_STEPS = (0.0, 0.05, DECISION)
HOLDOUT_STEPS = (DECISION,)


def steps_for(split: str) -> tuple[float, ...]:
    if split == "dev":
        return DEV_STEPS
    if split == "holdout":
        return HOLDOUT_STEPS
    raise ValueError(split)


def score_with_step(density: float, n_positive: int, step: float) -> int:
    bonus = 1 + step * max(n_positive - 1, 0)
    return round(100 * (1 - math.exp(-max(density, 0.0) * bonus / SATURATION)))


def rescore(matches: list, words: int, signals: list, step: float) -> int:
    per_category, _ = _accumulate(matches, words, signals)
    total = sum(per_category.values())
    positive = {c: v for c, v in per_category.items() if v > 0}
    return score_with_step(max(total, 0.0), len(positive), step)


def is_flagged(score: int, mode: str) -> bool:
    return label_for(score, mode) in ("noticeable", "strong")


def summarize(docs: list, scores: list) -> dict:
    human = [s for d, s in zip(docs, scores, strict=True) if d.label == "human"]
    model = [s for d, s in zip(docs, scores, strict=True) if d.label == "llm"]
    modes_h = [d.mode for d in docs if d.label == "human"]
    modes_m = [d.mode for d in docs if d.label == "llm"]
    return {"n_human": len(human), "n_llm": len(model),
            "mean_human": mean(human), "mean_llm": mean(model),
            "flagged_human": sum(is_flagged(s, m) for s, m in zip(human, modes_h, strict=True)),
            "flagged_llm": sum(is_flagged(s, m) for s, m in zip(model, modes_m, strict=True)),
            "auc": auc(model, human)}


def main() -> None:
    cached: dict[str, tuple] = {}
    for split in ("dev", "holdout"):
        docs = [d for d in load_docs(CORPUS, split=split)]
        reports = analyze_docs(docs)
        cached[split] = (docs, reports)
    print(f"decision: keep {DECISION}; holdout is not used to choose")
    for split in ("dev", "holdout"):
        docs, reports = cached[split]
        print(f"== main {split} ({len(docs)} texts) ==")
        for step in steps_for(split):
            scores = [rescore(r.matches, r.words, r.signals, step) for r in reports]
            s = summarize(docs, scores)
            a = f"{s['auc']:.4f}" if s["auc"] is not None else "-"
            print(f"step {step:<4} human {s['flagged_human']}/{s['n_human']} "
                  f"model {s['flagged_llm']}/{s['n_llm']} AUC {a} "
                  f"means {s['mean_human']:.1f}/{s['mean_llm']:.1f}")


if __name__ == "__main__":
    main()
