"""Build the human side of a second fresh set from downloaded PLOS articles and Project Gutenberg books.

python eval/build_fresh_human.py --plos plos.json --gutenberg DIR [--out eval/corpus_fresh_2] [--n-plos 30] [--per-book 3]

`plos.json` is a response of api.plos.org (`fq=doc_type:full`, fields id, title_display, author_display, publication_date,
introduction; articles from before 2022-11-30, CC BY). DIR holds `pgNNN.txt` books of the table BOOKS (public domain in
the US). It writes `<out>/human/<genre>__<slug>.txt` and `<out>/human_sources.csv` in the same form as the main corpus.
The set is meant to be read once: measure on it, never tune on it. Model texts for it are made separately.
Articles already in eval/corpus or eval/corpus_fresh are skipped.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from extract_extra_human import SOURCE_FIELDS, excerpts, words

MIN_INTRO_WORDS = 450
TARGET_WORDS = 520
BOOKS = {  # Project Gutenberg number -> (slug, title, author, year first published)
    "416": ("winesburg", "Winesburg, Ohio", "Sherwood Anderson", "1919"),
    "242": ("my-antonia", "My Ántonia", "Willa Cather", "1918"),
    "233": ("sister-carrie", "Sister Carrie", "Theodore Dreiser", "1900"),
    "73": ("red-badge", "The Red Badge of Courage", "Stephen Crane", "1895"),
    "219": ("heart-of-darkness", "Heart of Darkness", "Joseph Conrad", "1902"),
    "160": ("awakening", "The Awakening, and Selected Short Stories", "Kate Chopin", "1899"),
    "4517": ("ethan-frome", "Ethan Frome", "Edith Wharton", "1911"),
    "1056": ("martin-eden", "Martin Eden", "Jack London", "1909"),
    "24": ("o-pioneers", "O Pioneers!", "Willa Cather", "1913"),
    "1156": ("babbitt", "Babbitt", "Sinclair Lewis", "1922"),
}
_DOI = re.compile(r"10\.1371/journal\.pone\.\d+")


@dataclass(frozen=True)
class Excerpt:
    doi: str
    file: str
    text: str
    source: dict


def clip(text: str, target_words: int = TARGET_WORDS) -> str:
    """Whole sentences from the start of `text`, stopping after the one that reaches `target_words`; line breaks joined."""
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(text.split()))
    taken: list[str] = []
    count = 0
    for sentence in sentences:
        taken.append(sentence)
        count += words(sentence)
        if count >= target_words:
            break
    return " ".join(taken)


def plos_excerpts(docs: list[dict], known: set[str], n: int) -> list[Excerpt]:
    """The first `n` articles whose introduction has enough words and that are not in `known` (DOIs)."""
    out: list[Excerpt] = []
    for doc in docs:
        if len(out) == n:
            break
        doi = doc["id"]
        intro = doc.get("introduction") or ""
        intro = " ".join(intro) if isinstance(intro, list) else intro
        if doi in known or words(intro) < MIN_INTRO_WORDS:
            continue
        authors = doc.get("author_display") or ["unknown"]
        title = str(doc.get("title_display", ""))[:70]
        out.append(Excerpt(doi, f"academic__plos-{doi.removeprefix('10.1371/').replace('.', '-')}.txt", clip(intro), {
            "date": str(doc["publication_date"])[:10],
            "source": f"PLOS: https://doi.org/{doi} ({title}; {authors[0]} et al.), excerpt from the article introduction",
            "license": "CC BY 4.0", "notes": "second fresh set; read once, never tune on it", "writer": "native"}))
    return out


def known_dois(*folders: Path) -> set[str]:
    found: set[str] = set()
    for folder in folders:
        path = folder / "human_sources.csv"
        if path.exists():
            found |= set(_DOI.findall(path.read_text(encoding="utf-8")))
    return found


def book_excerpts(folder: Path, per_book: int, rng: random.Random) -> list[tuple[str, str, dict]]:
    out: list[tuple[str, str, dict]] = []
    for num, (slug, title, author, year) in BOOKS.items():
        path = folder / f"pg{num}.txt"
        if not path.exists():
            print(f"skipped {path.name}: not downloaded", file=sys.stderr)
            continue
        for k, text in enumerate(excerpts(path.read_text(encoding="utf-8"), rng, per_book), 1):
            out.append((f"fiction__{slug}-{k}.txt", text, {
                "date": year, "source": f"Project Gutenberg #{num}: {title}, {author} (excerpt)",
                "license": "Public domain (US)", "notes": "second fresh set; read once, never tune on it",
                "writer": "native"}))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--plos", type=Path, required=True)
    ap.add_argument("--gutenberg", type=Path, required=True, help="folder with pgNNN.txt files")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "corpus_fresh_2")
    ap.add_argument("--n-plos", type=int, default=30)
    ap.add_argument("--per-book", type=int, default=3)
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    docs = json.loads(args.plos.read_text(encoding="utf-8"))["response"]["docs"]
    items = [(e.file, e.text, e.source) for e in plos_excerpts(docs, known_dois(here / "corpus", here / "corpus_fresh"), args.n_plos)]
    items += book_excerpts(args.gutenberg, args.per_book, random.Random(args.seed))
    (args.out / "human").mkdir(parents=True, exist_ok=True)
    rows = []
    for name, text, source in items:
        (args.out / "human" / name).write_text(text + "\n", encoding="utf-8")
        rows.append({"file": f"human/{name}", **source})
    with (args.out / "human_sources.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} human texts to {args.out}")


if __name__ == "__main__":
    main()
