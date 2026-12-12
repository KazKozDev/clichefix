"""Does asking a model to polish its own text hide it from the detectors? (Liang et al., Patterns 2023)

python eval/elevate_check.py generate --out DIR --model qwen3:4b-instruct-2507-q4_K_M \\
    --base-url http://localhost:11434/v1 [--n 20] [--seed 1]
python eval/elevate_check.py score DIR --reference eval/results/ppl_stats.csv [--observer DIR --performer DIR]

`generate` picks model texts from the corpus (spread over the models), asks a local or OpenAI-compatible server to
"elevate the language" of each (the prompt of Liang et al.), and writes DIR/pairs.csv. `score` measures the original
and the elevated text and prints how many sit above the cut that lets 5% of the human texts through. `--reference` is
the CSV that `ppl_probe.py --csv` wrote (its human rows give the cuts). Run `score` after the server has unloaded its
model if the two Binoculars models need the memory.
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import GENRE_MODE, fpr_cut, load_docs, mean

ELEVATE = ("Elevate the provided text by employing literary language. Keep the meaning, the facts and the "
           "length. Return only the new text.\n\n{text}")
SIGNS = {"clichefix": 1, "mattr": 1, "perplexity": -1, "surprise_std": -1, "binoculars": -1}
FIELDS = ["file", "model", "genre", "original", "elevated"]


@dataclass(frozen=True)
class Row:
    cut: float          # in the signed space: a text is model-like when sign * value is above it
    before_rate: float
    after_rate: float
    before_mean: float
    after_mean: float


def pick_texts(docs: list, n: int, seed: int) -> list:
    """Model texts, taken in turn from each model so that every model is represented; seeded."""
    rng = random.Random(seed)
    by_model: dict[str, list] = {}
    for d in sorted((d for d in docs if d.label == "llm"), key=lambda d: d.file):
        by_model.setdefault(d.model, []).append(d)
    for group in by_model.values():
        rng.shuffle(group)
    picked: list = []
    while len(picked) < n and any(by_model.values()):
        for model in sorted(by_model):
            if by_model[model] and len(picked) < n:
                picked.append(by_model[model].pop())
    return picked


def elevate(text: str, ask: Callable[[str], str]) -> str:
    out = ask(ELEVATE.format(text=text)).strip()
    if not out:
        raise ValueError("the model returned an empty answer")
    return out


def detection_table(human: dict[str, list[float]], before: dict[str, list[float]], after: dict[str, list[float]],
                    fpr: float, signs: dict[str, int]) -> dict[str, Row]:
    """For each statistic: the cut that lets `fpr` of the human texts through, and the share of texts above it."""
    table = {}
    for stat, values in before.items():
        sign = signs[stat]
        cut = fpr_cut([sign * v for v in human[stat]], fpr)

        def rate(xs: list[float], sign: int = sign, cut: float = cut) -> float:
            return sum(sign * x > cut for x in xs) / len(xs)

        table[stat] = Row(cut, rate(values), rate(after[stat]), mean(values) or 0.0, mean(after[stat]) or 0.0)
    return table


def generate(args: argparse.Namespace) -> None:
    from clichefix import rewrite

    docs = pick_texts(load_docs(split="all"), args.n, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "pairs.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for i, d in enumerate(docs, 1):
            def ask(prompt: str, words: int = len(d.text.split())) -> str:
                return rewrite._ask(prompt, None, args.model, words, rewrite._post, args.base_url)

            try:
                new = elevate(d.text, ask)
            except (ValueError, rewrite.RewriteError) as exc:
                print(f"{i}/{len(docs)} {d.file}: skipped, {exc}", file=sys.stderr)
                continue
            writer.writerow({"file": d.file, "model": d.model, "genre": d.genre, "original": d.text, "elevated": new})
            fh.flush()
            print(f"{i}/{len(docs)} {d.file}", file=sys.stderr, flush=True)


def measure(text: str, genre: str, observer: str | None, performer: str | None) -> dict[str, float]:
    import perplexity

    from clichefix import analyze
    from clichefix.detectors._text import prose
    from clichefix.detectors.diversity import mattr

    out = {"clichefix": float(analyze(text, mode=GENRE_MODE.get(genre, "general")).score)}
    value = mattr(text)
    if value is not None:
        out["mattr"] = value
    if observer and performer:
        clean = prose(text)
        stats = perplexity.measure(clean, observer)
        bino = perplexity.measure_binoculars(clean, observer, performer)
        if stats and bino:
            out.update(perplexity=stats.perplexity, surprise_std=stats.surprise_std, binoculars=bino.score)
    return out


def score(args: argparse.Namespace) -> None:
    from clichefix.detectors.diversity import mattr

    with (args.dir / "pairs.csv").open(encoding="utf-8", newline="") as fh:
        pairs = list(csv.DictReader(fh))
    with args.reference.open(encoding="utf-8", newline="") as fh:
        reference = [r for r in csv.DictReader(fh) if r["label"] == "human"]
    human = {s: [float(r[s]) for r in reference] for s in ("clichefix", "perplexity", "surprise_std", "binoculars")
             if reference and s in reference[0]}
    human["mattr"] = [m for d in load_docs(split="all") if d.label == "human" and (m := mattr(d.text)) is not None]

    measured = [(measure(p["original"], p["genre"], args.observer, args.performer),
                 measure(p["elevated"], p["genre"], args.observer, args.performer)) for p in pairs]
    stats = [s for s in SIGNS if s in human and all(s in b and s in a for b, a in measured)]
    before = {s: [b[s] for b, _ in measured] for s in stats}
    after = {s: [a[s] for _, a in measured] for s in stats}
    table = detection_table(human, before, after, args.fpr, SIGNS)
    print(f"{len(pairs)} model texts; cut = the value that lets {args.fpr:.0%} of {len(reference)} human texts through\n")
    print("| statistic | cut | above the cut before | after | mean before | mean after |")
    print("|---|---|---|---|---|---|")
    for stat, row in table.items():
        print(f"| {stat} | {SIGNS[stat] * row.cut:.3g} | {row.before_rate:.0%} | {row.after_rate:.0%} | "
              f"{row.before_mean:.3g} | {row.after_mean:.3g} |")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--model", required=True)
    g.add_argument("--base-url", required=True)
    g.add_argument("--n", type=int, default=20)
    g.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("score")
    s.add_argument("dir", type=Path)
    s.add_argument("--reference", type=Path, required=True)
    s.add_argument("--observer")
    s.add_argument("--performer")
    s.add_argument("--fpr", type=float, default=0.05)
    args = ap.parse_args()
    if args.command == "generate":
        generate(args)
    else:
        score(args)


if __name__ == "__main__":
    main()
