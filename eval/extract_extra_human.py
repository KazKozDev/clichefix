"""Add learner, student and translated human texts to the corpus (plan 2.1.1).

    python eval/extract_extra_human.py --wi DIR --gutenberg FILE [FILE ...] [--seed 7] [--dry-run]

DIR is the unpacked `wi+locness` folder of the BEA-2019 release (Cambridge English Write & Improve learner
essays, LOCNESS native student essays). FILE are Project Gutenberg plain-text books of translated prose.
Writes `corpus/human/<genre>__<slug>.txt` and appends provenance (with a `writer` column) to
`corpus/human_sources.csv`. Then run `python eval/build_meta.py`.

The W&I and LOCNESS licences allow non-commercial research only and forbid passing the texts on:
keep them local (corpus texts are git-ignored), never publish more than 100 words of one.
Texts are copied as written, mistakes and all.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

from evallib import CORPUS

MIN_WORDS, MAX_WORDS = 200, 800
RELEASE = "2019-03-25"  # BEA-2019 release; the essays were written 2014-2018, before ChatGPT
SOURCE_FIELDS = ["file", "date", "source", "license", "notes", "writer"]

BOOKS = {  # Project Gutenberg number -> (short name, title and translator, year of this translation)
    "2554": ("crime-punishment", "Crime and Punishment (translated by Constance Garnett), Fyodor Dostoyevsky", "1914"),
    "2600": ("war-peace", "War and Peace (translated by Louise and Aylmer Maude), Leo Tolstoy", "1922"),
    "1399": ("anna-karenina", "Anna Karenina (translated by Constance Garnett), Leo Tolstoy", "1901"),
}


def words(text: str) -> int:
    return len(text.split())


def wi_candidates(root: Path) -> dict[str, list[dict]]:
    """Essays 200-800 words from the W&I train/dev files (levels A, B, C) and LOCNESS dev (N)."""
    out: dict[str, list[dict]] = {"A": [], "B": [], "C": [], "N": []}
    for path in sorted((root / "json").glob("*.json")):
        level = path.name[0]
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if MIN_WORDS <= words(rec["text"]) <= MAX_WORDS:
                out[level].append({"id": str(rec["id"]), "cefr": rec.get("cefr", level), "text": rec["text"].strip()})
    return out


def book_body(raw: str) -> str:
    start = re.search(r"\*\*\* START OF.*?\*\*\*", raw)
    end = re.search(r"\*\*\* END OF", raw)
    return raw[start.end():end.start()] if start and end else raw


def excerpts(raw: str, rng: random.Random, n: int) -> list[str]:
    """n non-overlapping runs of whole paragraphs, 300-650 words, from the middle 80% of the book; line wraps joined."""
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", book_body(raw))]
    lo, hi = int(len(paras) * 0.1), int(len(paras) * 0.9)
    used: list[tuple[int, int]] = []
    found: list[str] = []
    for _ in range(400):
        if len(found) == n:
            break
        i = rng.randrange(lo, hi)
        if any(a - 5 <= i <= b + 5 for a, b in used):
            continue
        j, parts, count = i, [], 0
        while j < hi and count < 300:
            p = paras[j]
            if p and not re.fullmatch(r"(?:CHAPTER|PART|BOOK|EPILOGUE)\b.*|[IVXLC]+\.?|[A-Z .,'-]{3,}", p):
                parts.append(p)
                count += words(p)
            j += 1
        text = "\n\n".join(parts)
        quoted = text.count("“") + text.count('"')
        if 300 <= count <= 650 and quoted < 40:
            used.append((i, j))
            found.append(text)
    return found


def append_sources(rows: list[dict]) -> None:
    path = CORPUS / "human_sources.csv"
    old = list(csv.DictReader(path.open(encoding="utf-8", newline="")))
    for r in old:
        r.setdefault("writer", "")
    known = {r["file"] for r in old}
    new = [r for r in rows if r["file"] not in known]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SOURCE_FIELDS)
        w.writeheader()
        w.writerows(old + new)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wi", type=Path, help="unpacked wi+locness folder")
    ap.add_argument("--gutenberg", type=Path, nargs="*", default=[], help="pgNNNN.txt files")
    ap.add_argument("--learners", type=int, default=25)
    ap.add_argument("--students", type=int, default=10)
    ap.add_argument("--per-book", type=int, default=3)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    (CORPUS / "human").mkdir(parents=True, exist_ok=True)
    out: list[tuple[str, str, dict]] = []  # file name, text, provenance row

    if args.wi:
        cand = wi_candidates(args.wi)
        share = {"A": 0.15, "B": 0.40, "C": 0.45}  # beginners write too little for 200 words, so fewer of them
        for level, frac in share.items():
            k = min(round(args.learners * frac), len(cand[level]))
            for rec in rng.sample(cand[level], k):
                name = f"social__wi-{level.lower()}-{rec['id'].replace('_', '-')}.txt"
                out.append((name, rec["text"], {
                    "date": RELEASE,
                    "source": f"Cambridge English Write & Improve corpus (BEA-2019 release 2.1), submission {rec['id']}, "
                              f"CEFR {rec['cefr']}, written by a non-native learner of English",
                    "license": "Cambridge English Write & Improve Dataset Licence: non-commercial research and "
                               "education only; keep local, publish under 100 words",
                    "notes": "kept as written, errors included; levels: A beginner, B intermediate, C advanced",
                    "writer": "learner"}))
        for rec in rng.sample(cand["N"], min(args.students, len(cand["N"]))):
            out.append((f"academic__locness-{rec['id'].replace('_', '-')}.txt", rec["text"], {
                "date": RELEASE,
                "source": f"LOCNESS corpus (Centre for English Corpus Linguistics, UCLouvain), essay {rec['id']}, "
                          "native English university student, via BEA-2019 release 2.1",
                "license": "LOCNESS licence: non-commercial use only, not to be passed to third parties; keep local",
                "notes": "kept as written, errors included", "writer": "native"}))

    for path in args.gutenberg:
        num = re.sub(r"\D", "", path.stem)
        if num not in BOOKS:
            raise SystemExit(f"{path}: unknown book, add it to BOOKS")
        short, title, year = BOOKS[num]
        for n, text in enumerate(excerpts(path.read_text(encoding="utf-8", errors="replace"), rng, args.per_book), 1):
            out.append((f"fiction__{short}-{n}.txt", text, {
                "date": f"{year}-01-01", "source": f"Project Gutenberg #{num}: {title} (excerpt)",
                "license": "Public domain (US)",
                "notes": "translated from Russian; hard line wraps joined; random excerpt; dated by the year of the translation",
                "writer": "translated"}))

    for name, text, _ in out:
        print(f"{name:60} {words(text):4} words")
        if not args.dry_run:
            (CORPUS / "human" / name).write_text(text + "\n", encoding="utf-8")
    if not args.dry_run:
        append_sources([{"file": f"human/{name}", **row} for name, _, row in out])
    print(f"{len(out)} texts{' (dry run, nothing written)' if args.dry_run else ' written'}")


if __name__ == "__main__":
    main()
