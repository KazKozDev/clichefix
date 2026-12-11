"""Scan eval/corpus, check it, and write corpus/meta.csv.

    python eval/build_meta.py [--check] [--min-words 150]

Model texts:  corpus/llm/<model>__<prompt_id>__<variant>.txt   (genre comes from prompts.yaml)
Human texts:  corpus/human/<genre>__<slug>.txt                  (provenance in corpus/human_sources.csv)

Fields you filled in by hand in an existing meta.csv (version, date, source, license) are kept.
Exit code 1 if anything is wrong, so it can run in CI.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

from evallib import (
    CHATGPT_RELEASE,
    CORPUS,
    GENRE_MODE,
    META_FIELDS,
    assign_split,
    load_prompts,
    load_variants,
)

LLM_NAME = re.compile(r"^(?P<model>[a-z0-9-]+)__(?P<prompt>[a-z]+-\d\d)__(?P<variant>[a-z_]+)$")
WRITERS = ("native", "learner", "translated")
HUMAN_NAME = re.compile(r"^(?P<genre>[a-z]+)__(?P<slug>[a-z0-9-]+)$")


def read_csv(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {row["file"]: row for row in csv.DictReader(fh)}


def build(corpus=CORPUS, min_words: int = 150, prompts_file=None, split: str | None = None) -> tuple[list[dict], list[str]]:
    """`split` forces one split name for every row (the fresh set uses "fresh"); None means the dev/holdout hash."""
    prompts = {p["id"]: p for p in load_prompts(prompts_file)}
    variants = {v["id"] for v in load_variants()}
    old = read_csv(corpus / "meta.csv")
    sources = read_csv(corpus / "human_sources.csv")
    rows: list[dict] = []
    problems: list[str] = []

    for path in sorted((corpus / "llm").glob("*.txt")):
        rel = f"llm/{path.name}"
        m = LLM_NAME.match(path.stem)
        if not m:
            problems.append(f"{rel}: name must be <model>__<prompt_id>__<variant>.txt")
            continue
        if m["prompt"] not in prompts:
            problems.append(f"{rel}: unknown prompt id {m['prompt']}")
            continue
        if m["variant"] not in variants:
            problems.append(f"{rel}: unknown variant {m['variant']}")
            continue
        prev = old.get(rel, {})
        generated = date.fromtimestamp(path.stat().st_mtime).isoformat()
        rows.append({
            "file": rel, "label": "llm", "genre": prompts[m["prompt"]]["genre"],
            "model": m["model"], "version": prev.get("version", ""),
            "date": prev.get("date") or generated, "prompt_id": m["prompt"],
            "variant": m["variant"], "source": prev.get("source", "generated"),
            "license": prev.get("license", ""), "split": split or assign_split(m["prompt"])})
        if not prev.get("version"):
            problems.append(f"{rel}: warning, model version is empty (fill it in meta.csv)")

    for path in sorted((corpus / "human").glob("*.txt")):
        rel = f"human/{path.name}"
        m = HUMAN_NAME.match(path.stem)
        if not m or m["genre"] not in GENRE_MODE:
            problems.append(f"{rel}: name must be <genre>__<slug>.txt, genre one of {sorted(GENRE_MODE)}")
            continue
        src = sources.get(rel)
        if not src:
            problems.append(f"{rel}: missing in human_sources.csv")
            continue
        if not (src.get("source") and src.get("license") and src.get("date")):
            problems.append(f"{rel}: human_sources.csv needs date, source and license")
            continue
        if (src.get("writer") or "native") not in WRITERS:
            problems.append(f"{rel}: writer must be one of {WRITERS}, got {src['writer']!r}")
            continue
        if src["date"] >= CHATGPT_RELEASE:
            problems.append(f"{rel}: dated {src['date']}, not before {CHATGPT_RELEASE}")
            continue
        rows.append({
            "file": rel, "label": "human", "genre": m["genre"], "model": "", "version": "",
            "date": src["date"], "prompt_id": "", "variant": "", "source": src["source"],
            "license": src["license"], "split": split or assign_split(path.stem),
            "writer": src.get("writer") or "native"})

    for r in rows:
        n = len((corpus / r["file"]).read_text(encoding="utf-8").split())
        if n < min_words:
            problems.append(f"{r['file']}: warning, only {n} words (detectors need {min_words}+)")
    return rows, problems


def summary(rows: list[dict]) -> str:
    genres = sorted({r["genre"] for r in rows})
    lines = [f"{'genre':10} {'human':>6} {'llm':>5}   (dev / other)"]
    for g in genres:
        h = [r for r in rows if r["genre"] == g and r["label"] == "human"]
        m = [r for r in rows if r["genre"] == g and r["label"] == "llm"]
        dev = sum(r["split"] == "dev" for r in h + m)
        lines.append(f"{g:10} {len(h):6} {len(m):5}   ({dev} / {len(h) + len(m) - dev})")
    lines.append(f"{'total':10} {sum(r['label'] == 'human' for r in rows):6} "
                 f"{sum(r['label'] == 'llm' for r in rows):5}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="check only, do not write meta.csv")
    ap.add_argument("--min-words", type=int, default=150)
    ap.add_argument("--corpus", type=Path, default=CORPUS, help="corpus folder (default eval/corpus)")
    ap.add_argument("--prompts", type=Path, default=None, help="prompt file (default eval/prompts/prompts.yaml)")
    ap.add_argument("--split", default=None, help="give every row this split name, e.g. fresh")
    args = ap.parse_args(argv)
    rows, problems = build(args.corpus, min_words=args.min_words, prompts_file=args.prompts, split=args.split)
    errors = [p for p in problems if "warning" not in p]
    for p in problems:
        print(p, file=sys.stderr)
    if not args.check and not errors:
        with (args.corpus / "meta.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=META_FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {args.corpus / 'meta.csv'} ({len(rows)} rows)")
    print(summary(rows))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
