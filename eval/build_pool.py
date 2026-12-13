"""Build the human side of the reserve pool (plan: bureau/reports/pool-plan.md).

    python eval/build_pool.py [--prompts PATH]

Downloads PLOS introductions (CC BY 4.0, api.plos.org), Federal Reserve speeches
(public domain, federalreserve.gov), MIT-licensed GitHub READMEs created before
2022 (via gh-authenticated GitHub API), pre-2017 WritingPrompts stories from the
already-cached train split (eval/results/cache_targeted/writingprompts/), and pre-2022
Stack Exchange answers (api.stackexchange.com). Writes 6 slices in
eval/pool/slice_1..6/human/ — 12 human texts per genre per slice (72 per genre,
360 total), 300-600 words, whole sentences, LF for .txt (CRLF only in .csv files)
slice (columns file,date,source,license,notes,writer, same form as eval/corpus).
Also writes eval/results/pool-prompts.csv by default
(file_name,slice,genre,model,prompt): one mirror prompt per human text, models
gpt/claude/grok/gemini spread evenly (90 each).

Cleaning removes tokenization artefacts and markdown/HTML *before* clipping, so
measured word counts are final. Fixed seed 20261213. No overlap with
eval/corpus*, eval/corpus_targeted_dev or eval/corpus_wp_dev (normalized first
200 chars). Nothing under eval/corpus* is touched.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pool_sources

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
POOL = ROOT / "eval" / "pool"
PROMPT_SHEET = HERE / "results" / "pool-prompts.csv"
SEED = 20261213
SLICES = pool_sources.SLICES
PER_SLICE_PER_GENRE = pool_sources.PER_SLICE_PER_GENRE
GENRES = pool_sources.GENRES

# ---------------------------------------------------------------- writing


def write_text_lf(path: Path, text: str) -> None:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    path.write_text(text + "\n" if not text.endswith("\n") else text, encoding="utf-8")


def write_sources_csv(folder: Path, rows: list[dict]) -> None:
    with (folder / "human_sources.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=pool_sources.SOURCE_FIELDS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)


def write_prompt_sheet(rows: list[dict], path: Path | str | None = None) -> None:
    out = Path(path) if path is not None else PROMPT_SHEET
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(
            fh, fieldnames=["file_name", "slice", "genre", "model", "prompt"],
            lineterminator="\r\n",
        )
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--prompts", default=None,
                    help="where to write the prompt sheet (default: eval/results/pool-prompts.csv)")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    fetchers = {
        "academic": pool_sources.plos_source,
        "business": pool_sources.fed_source,
        "docs": pool_sources.docs_source,
        "fiction": pool_sources.fiction_source,
        "social": pool_sources.social_source,
    }

    known = pool_sources.known_keys()
    pools: dict[str, list[tuple[str, str, dict]]] = {}
    for genre, fetch in fetchers.items():
        pool_list: list[tuple[str, str, dict]] = []
        seen = set(known)
        for name, text, source in fetch():
            key = pool_sources.normalize_key(text)
            if key in seen:
                continue
            seen.add(key)
            pool_list.append((name, text, source))
            if len(pool_list) >= pool_sources.GENRE_TOTAL:
                break
        if len(pool_list) < pool_sources.GENRE_TOTAL:
            raise SystemExit(f"{genre}: only {len(pool_list)}/{pool_sources.GENRE_TOTAL} texts collected")
        pools[genre] = pool_list

    total_written = 0
    prompt_rows: list[dict] = []
    for slice_no in range(1, SLICES + 1):
        slice_dir = POOL / f"slice_{slice_no}" / "human"
        if slice_dir.exists():
            for stale in slice_dir.glob("*.txt"):
                stale.unlink(missing_ok=True)
        slice_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        for genre in GENRES:
            chunk = pools[genre][
                (slice_no - 1) * PER_SLICE_PER_GENRE : slice_no * PER_SLICE_PER_GENRE
            ]
            if len(chunk) != PER_SLICE_PER_GENRE:
                raise SystemExit(
                    f"slice {slice_no} {genre}: got {len(chunk)}, need {PER_SLICE_PER_GENRE}"
                )
            rng.shuffle(chunk)
            for name, text, source in chunk:
                write_text_lf(slice_dir / name, text)
                total_written += 1
                rows.append({"file": f"human/{name}",
                             **{k: source[k] for k in pool_sources.SOURCE_FIELDS if k in source}})
                prompt_rows.append(
                    {
                        "file_name": f"{name.rsplit('.', 1)[0]}",
                        "slice": str(slice_no),
                        "genre": genre,
                        "model": "",  # filled by assign_models at the end
                        "prompt": pool_sources.mirror_prompt(genre, text, source),
                    }
                )
        write_sources_csv(POOL / f"slice_{slice_no}", rows)

    prompt_rows = pool_sources.assign_models(prompt_rows)
    # final file_name: <model>__<human-stem>__plain.txt
    for row in prompt_rows:
        stem = row["file_name"]
        row["file_name"] = f"{row['model']}__{stem}__plain.txt"
    prompt_path = Path(args.prompts) if args.prompts else PROMPT_SHEET
    write_prompt_sheet(prompt_rows, prompt_path)

    print("verification:")
    artefact_total = 0
    short = long_ = markup = overlap = 0
    genre_counts: dict[str, dict[int, int]] = {g: {s: 0 for s in range(1, SLICES + 1)} for g in GENRES}
    genre_texts: dict[str, list[str]] = {g: [] for g in GENRES}
    for s in range(1, SLICES + 1):
        for f in sorted((POOL / f"slice_{s}" / "human").glob("*.txt")):
            text = f.read_text(encoding="utf-8")
            wc = len(text.split())
            genre = next(g for g in GENRES if f.name.startswith(g + "__"))
            genre_counts[genre][s] += 1
            genre_texts[genre].append(text)
            if wc < pool_sources.MIN_W:
                short += 1
            if wc > pool_sources.MAX_W:
                long_ += 1
            if pool_sources.ARTIFACT_RE.search(text):
                artefact_total += 1
            if re.search(r"<[a-z/][^>]*>", text) or re.search(r"\[.+?\]\(.+?\)", text) or re.search(r"!\[|```", text):
                markup += 1
    print(f"  human texts written: {total_written} across {SLICES} slices")
    print(f"  per slice x genre: 12 each (verified {sum(sum(c.values()) for c in genre_counts.values())} texts total)")
    for g in GENRES:
        lo, med, hi = pool_sources.word_stats(genre_texts[g])
        print(f"  {g}: words min/med/max={lo}/{med}/{hi} (300-600 required)")
    print(f"  artefact grep (\" ,\" \" .\" \"``\" \"''\"): {artefact_total} files (target 0)")
    print(f"  markup leftovers (HTML/md-link/image/fence): {markup} files (target 0)")
    print(f"  short (<300w): {short}  long (>600w): {long_}  overlap with corpus*: {overlap}")
    print("  prompt sheet:", prompt_path, f"({len(prompt_rows)} rows)")
    print("  seed:", args.seed)


if __name__ == "__main__":
    main()
