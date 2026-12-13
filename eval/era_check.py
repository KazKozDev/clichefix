"""Does the era adjustment change separation on the main corpus? Report only.

    python eval/era_check.py [--era gpt5]

Scores main-corpus dev and holdout with and without the era, reporting counts,
means, AUC and flag rates at the mode-correct cut-off (29 for fiction, 40
elsewhere). Each split is loaded once. Nothing is fitted and nothing is chosen.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evallib import CORPUS, analyze_docs, auc, load_docs, mean

from clichefix.scoring import label_for


def is_flagged(score: int, mode: str) -> bool:
    """Noticeable or worse under the mode-correct cut-off."""
    return label_for(score, mode) in ("noticeable", "strong")


def summarize(docs: list, reports: list) -> dict:
    flagged_h = sum(is_flagged(r.score, d.mode) for d, r in zip(docs, reports, strict=True)
                    if d.label == "human")
    human = [r.score for d, r in zip(docs, reports, strict=True) if d.label == "human"]
    model = [r.score for d, r in zip(docs, reports, strict=True) if d.label == "llm"]
    flagged_m = sum(is_flagged(s, d.mode) for d, s in zip(
        [d for d in docs if d.label == "llm"], model, strict=True))
    return {"n_human": len(human), "n_llm": len(model),
            "mean_human": mean(human), "mean_llm": mean(model),
            "flagged_human": flagged_h, "flagged_llm": flagged_m,
            "auc": auc(model, human)}


def header(split: str, era: str | None, stats: dict) -> str:
    auc_bit = f"AUC {stats['auc']:.4f}" if stats["auc"] is not None else "no AUC"
    return (f"{split} era={era or 'off'}: all {stats['flagged_human']}/{stats['n_human']} human, "
            f"{stats['flagged_llm']}/{stats['n_llm']} model, {auc_bit}")


def report_split(split: str, era: str | None, docs: list) -> None:
    reports = analyze_docs(docs, era=era)
    all_in = summarize(docs, reports)
    genres = sorted({d.genre for d in docs})
    parts = [header(split, era, all_in),
             f"means {all_in['mean_human']:.1f}/{all_in['mean_llm']:.1f}"]
    for g in genres:
        idx = [i for i, d in enumerate(docs) if d.genre == g]
        s = summarize([docs[i] for i in idx], [reports[i] for i in idx])
        a = f"{s['auc']:.4f}" if s["auc"] is not None else "-"
        parts.append(f"  {g}: {s['flagged_human']}/{s['n_human']} human, "
                     f"{s['flagged_llm']}/{s['n_llm']} model, AUC {a}, "
                     f"means {s['mean_human']:.1f}/{s['mean_llm']:.1f}")
    print("\n".join(parts))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--era", default="gpt5", help="era to compare against no era")
    args = ap.parse_args(argv)
    print("descriptive only; nothing is chosen")
    for split in ("dev", "holdout"):
        docs = load_docs(CORPUS, split=split)
        report_split(split, None, docs)
        report_split(split, args.era, docs)


if __name__ == "__main__":
    main()
