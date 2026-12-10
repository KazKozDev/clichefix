"""Run other prose linters over the corpus and compare them with clichefix (plan 6.2).

    # in an environment that has the other tool installed (each tool is scored where it lives):
    python eval/compare_tools.py score slop-guard results/cmp_slop-guard.csv
    python eval/compare_tools.py score defluff    results/cmp_defluff.csv
    # programs run as processes (set SLOPVAC_BIN / SLOP_CHOP_BIN to their paths; slopvac also needs Vale on PATH):
    SLOPVAC_BIN=.../slopvac SLOP_CHOP_BIN=.../slop-chop python eval/compare_tools.py score slopvac results/cmp_slopvac.csv
    # in the clichefix environment:
    python eval/compare_tools.py report results/cmp_slop-guard.csv results/cmp_defluff.csv

`score` needs only the standard library plus the tool itself. A score is "how much slop", higher = more, 0..100.
(slop-guard and slopvac rate 100 = clean, so they are inverted; slop-chop's `score` is already 0 = none.) `report` prints, for dev, holdout and all texts: AUC (a model
text scores above a human text), and the share of model texts caught when the threshold lets 5% or 10% of human
texts through. Thresholds are picked on the same texts for every tool, so no tool gets a favourable cut-off.
Tools see the same text; clichefix is shown twice, once told the genre (as run_eval.py does) and once in `general` mode.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

CORPUS = Path(__file__).resolve().parent / "corpus"


def read_meta() -> list[dict]:
    with (CORPUS / "meta.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def score_with(tool: str, text: str) -> tuple[float, str]:
    if tool == "slop-guard":
        from slop_guard import analyze_text

        return 100.0 - float(analyze_text(text)["score"]), ""
    if tool == "defluff":
        from defluff import detect

        r = detect(text)
        return 100.0 * r.slop_score, "low-confidence" if r.low_confidence else ""
    if tool == "slop-chop":
        out = subprocess.run([os.environ.get("SLOP_CHOP_BIN", "slop-chop"), "score", "--json"], input=text,
                             capture_output=True, text=True, check=True, timeout=120)
        return float(json.loads(out.stdout)["value"]), ""
    if tool == "slopvac":
        # text is passed as Markdown (the most generous reading: formatting rules can fire); exit 1 only means
        # "below threshold", exit 2 means Vale did not run, which we record
        out = subprocess.run([os.environ.get("SLOPVAC_BIN", "slopvac"), "lint", "--stdin", "--language", "markdown",
                              "--format", "json"], check=False, input=text, capture_output=True, text=True,
                             timeout=300)
        data = json.loads(out.stdout)
        return 100.0 - float(data["summary"]["score"]), "incomplete" if out.returncode == 2 else ""
    raise SystemExit(f"unknown tool {tool!r}")


def cmd_score(tool: str, out: str) -> None:
    rows = []
    for m in read_meta():
        text = (CORPUS / m["file"]).read_text(encoding="utf-8")
        score, note = score_with(tool, text)
        rows.append({"file": m["file"], "score": f"{score:.3f}", "note": note})
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "score", "note"])
        w.writeheader()
        w.writerows(rows)
    print(f"{tool}: {len(rows)} texts -> {out}")


def cmd_report(paths: list[str]) -> None:
    from evallib import analyze_docs, auc, load_docs, split_scores

    docs = load_docs(split="all")
    tools: dict[str, dict[str, float]] = {}
    for label, mode in (("clichefix (genre mode)", None), ("clichefix (general mode)", "general")):
        reps = analyze_docs(docs, True, None, False, mode)
        tools[label] = {d.file: float(r.score) for d, r in zip(docs, reps, strict=True)}
    for p in paths:
        with open(p, encoding="utf-8", newline="") as fh:
            tools[Path(p).stem.removeprefix("cmp_")] = {r["file"]: float(r["score"]) for r in csv.DictReader(fh)}

    def caught_at(human: list[float], llm: list[float], fpr: float) -> float:
        ranked = sorted(human, reverse=True)
        k = max(int(len(ranked) * fpr), 0)
        cut = ranked[k] if k < len(ranked) else -1.0  # strictly above the (k+1)-th highest human score
        return sum(s > cut for s in llm) / len(llm)

    for split in ("dev", "holdout", "all"):
        sel = [d for d in docs if split == "all" or d.split == split]
        n_h = sum(d.label == "human" for d in sel)
        print(f"\n{split}: {n_h} human, {len(sel) - n_h} model texts")
        print(f"  {'tool':26} {'AUC':>6} {'caught @5% FP':>14} {'caught @10% FP':>15}")
        for name, sc in tools.items():
            h, m = split_scores(sel, [sc[d.file] for d in sel])
            print(f"  {name:26} {auc(m, h):6.3f} {caught_at(h, m, 0.05):14.0%} {caught_at(h, m, 0.10):15.0%}")
    print("\nAUC by model (all texts)")
    models = sorted({d.model for d in docs if d.label == "llm"})
    print(f"  {'tool':26} " + " ".join(f"{m:>9}" for m in models))
    humans = [d for d in docs if d.label == "human"]
    for name, sc in tools.items():
        cells = []
        for m in models:
            sel = humans + [d for d in docs if d.label == "llm" and d.model == m]
            h, ms = split_scores(sel, [sc[d.file] for d in sel])
            cells.append(f"{auc(ms, h):9.3f}")
        print(f"  {name:26} " + " ".join(cells))
    print("\nAUC by genre (all texts)")
    genres = sorted({d.genre for d in docs})
    print(f"  {'tool':26} " + " ".join(f"{g:>9}" for g in genres))
    for name, sc in tools.items():
        cells = []
        for g in genres:
            sel = [d for d in docs if d.genre == g]
            h, ms = split_scores(sel, [sc[d.file] for d in sel])
            cells.append(f"{auc(ms, h):9.3f}")
        print(f"  {name:26} " + " ".join(cells))
    print("\nhuman texts by writer: mean score and share above each tool's 90th percentile of native texts")
    for name, sc in tools.items():
        native = sorted(sc[d.file] for d in humans if d.writer == "native")
        cut = native[int(len(native) * 0.9)]
        parts = []
        for w in ("native", "learner", "translated"):
            v = [sc[d.file] for d in humans if d.writer == w]
            parts.append(f"{w} mean {sum(v) / len(v):5.1f} above-cut {sum(x > cut for x in v) / len(v):4.0%}")
        print(f"  {name:26} " + " | ".join(parts))


def main() -> None:
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "score":
        cmd_score(a[1], a[2])
    elif len(a) >= 2 and a[0] == "report":
        sys.path.insert(0, str(Path(__file__).parent))
        cmd_report(a[1:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
