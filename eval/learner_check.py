"""Are texts by non-native writers flagged more often than native ones? (Liang et al., Patterns 2023)

python eval/learner_check.py --reference eval/results/ppl_stats.csv

`--reference` is the CSV that `ppl_probe.py --csv` wrote (all splits in one file; the columns clichefix, perplexity,
surprise_std, top10_share and binoculars are used when present). For each statistic the cut lets 5% of the native
human texts through; the table shows how many learner texts and how many native social texts are above it, and the
means. It also shows how often the vocabulary-richness marker (`div-rich-vocabulary`) fires for each group.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import fpr_cut, load_docs

SIGNS = {"clichefix": 1, "perplexity": -1, "surprise_std": -1, "top10_share": 1, "binoculars": -1}


@dataclass(frozen=True)
class Row:
    cut: float
    learner_n: int
    learner_rate: float
    native_social_rate: float
    learner_mean: float
    native_social_mean: float
    native_mean: float


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def learner_table(rows: list[dict], signs: dict[str, int], fpr: float) -> dict[str, Row]:
    """`rows` are dicts with label, writer, genre and one string value per statistic."""
    human = [r for r in rows if r["label"] == "human"]
    groups = {"learner": [r for r in human if r["writer"] == "learner"],
              "social": [r for r in human if r["writer"] == "native" and r["genre"] == "social"],
              "native": [r for r in human if r["writer"] == "native"]}
    if not groups["learner"]:
        raise ValueError("no learner texts in the rows")
    table = {}
    for stat, sign in signs.items():
        values = {g: [float(r[stat]) for r in rs] for g, rs in groups.items()}
        cut = fpr_cut([sign * v for v in values["native"]], fpr)

        def rate(xs: list[float], sign: int = sign, cut: float = cut) -> float:
            return sum(sign * x > cut for x in xs) / len(xs) if xs else float("nan")

        table[stat] = Row(cut, len(values["learner"]), rate(values["learner"]), rate(values["social"]),
                          _mean(values["learner"]), _mean(values["social"]), _mean(values["native"]))
    return table


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--fpr", type=float, default=0.05)
    args = ap.parse_args()

    from clichefix.detectors.diversity import detect, mattr

    docs = [d for d in load_docs(split="all") if d.label == "human"]
    writer = {d.file: d.writer for d in docs}
    with args.reference.open(encoding="utf-8", newline="") as fh:
        rows = [{**r, "writer": writer.get(r["file"], "")} for r in csv.DictReader(fh)]
    signs = {s: v for s, v in SIGNS.items() if rows and s in rows[0]}
    table = learner_table(rows, signs, args.fpr)
    n_learner = next(iter(table.values())).learner_n
    print(f"{n_learner} learner texts; cut = the value that lets {args.fpr:.0%} of the native human texts through\n")
    print("| statistic | cut | learners above | native social above | mean: learners | native social | all native |")
    print("|---|---|---|---|---|---|---|")
    for stat, r in table.items():
        print(f"| {stat} | {signs[stat] * r.cut:.3g} | {r.learner_rate:.0%} | {r.native_social_rate:.0%} | "
              f"{r.learner_mean:.3g} | {r.native_social_mean:.3g} | {r.native_mean:.3g} |")

    print("\nvocabulary richness (MATTR; the marker fires from 0.72)")
    print("| group | texts | mean MATTR | marker fires |")
    print("|---|---|---|---|")
    for name, sel in (("learners", [d for d in docs if d.writer == "learner"]),
                      ("native social", [d for d in docs if d.writer == "native" and d.genre == "social"]),
                      ("all native", [d for d in docs if d.writer == "native"])):
        values = [m for m in (mattr(d.text) for d in sel) if m is not None]
        fired = sum(bool(detect(d.text)) for d in sel)
        print(f"| {name} | {len(sel)} | {_mean(values):.3f} | {fired} ({fired / len(sel):.0%}) |")


if __name__ == "__main__":
    main()
