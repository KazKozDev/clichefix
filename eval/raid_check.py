"""Run clichefix on a part of the RAID benchmark (Dugan et al., ACL 2024) and report how many model texts it catches.

python eval/raid_check.py PARQUET [--fpr 0.05] [--per-model 300] [--per-attack 150] [--seed 1]

RAID's rule: set the threshold so that only 5% of the human texts are flagged, then count the model texts above it.
The package `raid-bench` pins old numpy and pandas, so the metric is repeated here (it is simple). Input is a
labelled RAID train file in Parquet (Hugging Face `liamdugan/raid`, branch refs/convert/parquet); it needs pandas and
pyarrow. Czech, German and code domains are dropped: clichefix checks English prose.

RAID texts come from 2023-2024 and older models, so the numbers say how clichefix does against other detectors on
shared data; they do not replace the corpus check (docs/corpus-checks.md).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import fpr_cut

NOT_ENGLISH_PROSE = ("czech", "german", "code")
HUMAN = "human"
CLEAN = "none"
MAX_HUMAN = 2000  # human texts that set the threshold


@dataclass(frozen=True)
class Rate:
    n: int
    rate: float


@dataclass(frozen=True)
class AttackRow:
    machine_n: int
    machine_rate: float
    human_n: int
    human_rate: float


@dataclass(frozen=True)
class Result:
    cut: float
    human: Rate                  # clean human texts above the cut (should be close to the chosen rate)
    machine: Rate                # all clean model texts sampled
    by_model: dict[str, Rate]
    by_attack: dict[str, AttackRow]


def select_rows(df: Any, n: int, seed: int, **equals: str) -> Any:
    """Rows where every given column has the given value; a seeded sample of at most n of them."""
    mask = None
    for column, value in equals.items():
        part = df[column] == value
        mask = part if mask is None else mask & part
    rows = df if mask is None else df[mask]
    return rows if len(rows) <= n else rows.sample(n=n, random_state=seed)


def _above(scores: list[float], cut: float) -> Rate:
    return Rate(len(scores), sum(s > cut for s in scores) / len(scores) if scores else 0.0)


def run(df: Any, score_texts: Callable[[list[str]], list[float]], fpr: float, per_model: int,
        per_attack: int, seed: int, max_human: int = MAX_HUMAN) -> Result:
    """`df` has the columns model, attack and text. `score_texts` returns one score per text (higher = more model-like)."""
    humans = select_rows(df, max_human, seed, model=HUMAN, attack=CLEAN)
    if len(humans) == 0:
        raise ValueError("no clean human texts to set the threshold on")
    human_scores = score_texts(list(humans["text"]))
    cut = fpr_cut(human_scores, fpr)

    by_model: dict[str, Rate] = {}
    machine_scores: list[float] = []
    for model in sorted(set(df["model"]) - {HUMAN}):
        rows = select_rows(df, per_model, seed, model=model, attack=CLEAN)
        scores = score_texts(list(rows["text"]))
        by_model[model] = _above(scores, cut)
        machine_scores += scores

    by_attack: dict[str, AttackRow] = {}
    machine_df = df[df["model"] != HUMAN]
    for attack in sorted(set(df["attack"]) - {CLEAN}):
        m = _above(score_texts(list(select_rows(machine_df, per_attack, seed, attack=attack)["text"])), cut)
        h = _above(score_texts(list(select_rows(df, per_attack, seed, model=HUMAN, attack=attack)["text"])), cut)
        by_attack[attack] = AttackRow(m.n, m.rate, h.n, h.rate)
    return Result(cut, _above(human_scores, cut), _above(machine_scores, cut), by_model, by_attack)


def format_result(result: Result, fpr: float) -> str:
    head = (f"threshold: score above {result.cut:g} (human texts flagged: {result.human.rate:.1%} of "
            f"{result.human.n}, target {fpr:.0%})")
    lines = [head, "", "| generator | texts | caught |", "|---|---|---|"]
    lines += [f"| {m} | {r.n} | {r.rate:.0%} |" for m, r in result.by_model.items()]
    lines += [f"| all | {result.machine.n} | {result.machine.rate:.0%} |", "",
              "| attack | model texts | caught | human texts | flagged |", "|---|---|---|---|---|"]
    lines += [f"| {a} | {r.machine_n} | {r.machine_rate:.0%} | {r.human_n} | {r.human_rate:.1%} |"
              for a, r in result.by_attack.items()]
    return "\n".join(lines)


def load(path: Path) -> Any:
    import pandas as pd

    df = pd.read_parquet(path, columns=["model", "attack", "domain", "generation"])
    df = df[~df["domain"].isin(NOT_ENGLISH_PROSE)]
    return df.rename(columns={"generation": "text"}).reset_index(drop=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("parquet", type=Path)
    ap.add_argument("--fpr", type=float, default=0.05, help="share of human texts allowed above the threshold")
    ap.add_argument("--per-model", type=int, default=300)
    ap.add_argument("--per-attack", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", default="general", help="clichefix mode (RAID abstracts are academic prose)")
    args = ap.parse_args()

    from clichefix import analyze

    def score_texts(texts: list[str]) -> list[float]:
        return [float(analyze(t, mode=args.mode).score) for t in texts]

    df = load(args.parquet)
    print(f"{len(df)} English-prose rows, domains: {sorted(set(df['domain']))}", file=sys.stderr)
    print(format_result(run(df, score_texts, args.fpr, args.per_model, args.per_attack, args.seed), args.fpr))


if __name__ == "__main__":
    main()
