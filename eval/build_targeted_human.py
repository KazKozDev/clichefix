"""Build the human side of the targeted dev/holdout eval sets (plan: reports/newset-plan.md).

    python eval/build_targeted_human.py [--only plos|novels|stories]

Downloads PLOS article introductions (CC BY 4.0, via api.plos.org) and Project Gutenberg
books/stories (US public domain), all dated before evallib.CHATGPT_RELEASE, and writes
90 academic intros + 90 fiction excerpts split into eval/corpus_targeted_dev/human/ and
eval/corpus_targeted_holdout/human/, plus one human_sources.csv per folder in the same
form as eval/corpus/human_sources.csv. Raw downloads go to eval/results/cache_targeted/
(git-ignored). Model texts for these sets are collected separately; meta.csv comes later
via eval/build_meta.py (see the plan). Nothing under eval/corpus*/ is touched.

Counts: dev = 50 PLOS + 34 novel excerpts (17 books x 2) + 16 story excerpts;
holdout = 40 PLOS + 26 novel excerpts (13 books x 2) + 14 story excerpts.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_fresh_human import clip as clip_sentences
from evallib import CHATGPT_RELEASE
from extract_extra_human import SOURCE_FIELDS, book_body, words

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = HERE / "results" / "cache_targeted"
DEV = HERE / "corpus_targeted_dev"
HOLDOUT = HERE / "corpus_targeted_holdout"

UA = {"User-Agent": "clichefix-eval/1.0 (research corpus builder; contact via repo)"}
MIN_INTRO_WORDS = 400
INTRO_TARGET = 450
FIC_LO, FIC_HI = 350, 550
SEED_NOVELS, SEED_STORIES = 31, 32

# (label, query, date band). Bands cycle so both splits span all years.
_BANDS = {
    "A": "[2014-01-01T00:00:00Z TO 2017-12-31T23:59:59Z]",
    "B": "[2018-01-01T00:00:00Z TO 2020-12-31T23:59:59Z]",
    "C": "[2021-01-01T00:00:00Z TO 2022-11-29T23:59:59Z]",
}
PLOS_QUERIES = [
    ("bats", "foraging bats artificial light", "A"),
    ("dairy", "lactic acid bacteria fermented dairy", "B"),
    ("dengue", "dengue transmission coastal", "C"),
    ("rice", "rice salinity tolerance", "A"),
    ("bilingual", "bilingualism executive attention aging", "B"),
    ("microplastic", "microplastic bivalve estuary", "C"),
    ("knee", "knee ligament gait rehabilitation", "A"),
    ("amphibian", "amphibian acoustic monitoring wetland", "B"),
    ("fibre", "dietary fibre blood glucose", "C"),
    ("beetle", "bark beetle outbreak forest", "A"),
    ("bees", "wildflower bee farmland abundance", "B"),
    ("noise", "noise exposure blood pressure workers", "C"),
    ("tilapia", "tilapia cold tolerance farmed", "A"),
    ("reading", "eye-tracking reading fatigue screen paper", "B"),
    ("snowmelt", "snowmelt streamflow mountain basin", "C"),
    ("vaccine", "influenza vaccination elderly antibody", "A"),
]
PLOS_ROWS = 16  # 16 queries x 16 rows ~= 250 candidates

# (pg number, slug, title, author, first-published year). Order interleaves eras/authors;
# dev takes the first working entries, holdout the next (disjoint books by construction).
NOVELS_DEV = [
    (2852, "hound", "The Hound of the Baskervilles", "Arthur Conan Doyle", "1902"),
    (78, "tarzan", "Tarzan of the Apes", "Edgar Rice Burroughs", "1912"),
    (2641, "room-view", "A Room with a View", "E. M. Forster", "1908"),
    (805, "this-side", "This Side of Paradise", "F. Scott Fitzgerald", "1920"),
    (1695, "thursday", "The Man Who Was Thursday", "G. K. Chesterton", "1908"),
    (139, "lost-world", "The Lost World", "Arthur Conan Doyle", "1912"),
    (2891, "howards-end", "Howards End", "E. M. Forster", "1910"),
    (62, "princess-mars", "A Princess of Mars", "Edgar Rice Burroughs", "1912"),
    (204, "father-brown", "The Innocence of Father Brown", "G. K. Chesterton", "1911"),
    (9830, "beautiful-damned", "The Beautiful and Damned", "F. Scott Fitzgerald", "1922"),
    (144, "voyage-out", "The Voyage Out", "Virginia Woolf", "1915"),
    (558, "39-steps", "The Thirty-Nine Steps", "John Buchan", "1915"),
    (2226, "kim", "Kim", "Rudyard Kipling", "1901"),
    (2360, "riddle-sands", "The Riddle of the Sands", "Erskine Childers", "1903"),
    (4300, "ulysses", "Ulysses", "James Joyce", "1922"),
    (284, "house-mirth", "The House of Mirth", "Edith Wharton", "1905"),
    (1013, "first-men", "The First Men in the Moon", "H. G. Wells", "1901"),
    (221, "return-holmes", "The Return of Sherlock Holmes", "Arthur Conan Doyle", "1905"),
    (126, "poison-belt", "The Poison Belt", "Arthur Conan Doyle", "1913"),
    (605, "pellucidar", "Pellucidar", "Edgar Rice Burroughs", "1915"),
]
NOVELS_HOLDOUT = [
    (3289, "valley-fear", "The Valley of Fear", "Arthur Conan Doyle", "1915"),
    (1059, "world-set-free", "The World Set Free", "H. G. Wells", "1914"),
    (55, "wizard-oz", "The Wonderful Wizard of Oz", "L. Frank Baum", "1900"),
    (289, "willow", "The Wind in the Willows", "Kenneth Grahame", "1908"),
    (17396, "secret-garden", "The Secret Garden", "Frances Hodgson Burnett", "1911"),
    (1164, "iron-heel", "The Iron Heel", "Jack London", "1908"),
    (268, "octopus", "The Octopus", "Frank Norris", "1901"),
    (4382, "pit", "The Pit", "Frank Norris", "1903"),
    (2070, "last-man", "To the Last Man", "Zane Grey", "1922"),
    (419, "magic-oz", "The Magic of Oz", "L. Frank Baum", "1919"),
    (2014, "lodger", "The Lodger", "Marie Belloc Lowndes", "1913"),
    (794, "wouldbegoods", "The Wouldbegoods", "Edith Nesbit", "1901"),
    (1158, "penrod-sam", "Penrod and Sam", "Booth Tarkington", "1916"),
    (64, "gods-mars", "The Gods of Mars", "Edgar Rice Burroughs", "1913"),
    (551, "land-time", "The Land That Time Forgot", "Edgar Rice Burroughs", "1918"),
    (1450, "pollyanna", "Pollyanna", "Eleanor H. Porter", "1913"),
    (498, "rebecca", "Rebecca of Sunnybrook Farm", "Kate Douglas Wiggin", "1903"),
]
N_NOVEL_DEV, N_NOVEL_HOLDOUT = 17, 13

# (pg number, slug, title, author, first-published year). PG hosting = US public domain;
# years per standard bibliographies (spot-checked against Wikipedia for the famous ones).
STORIES_DEV = [
    (32032, "second-variety", "Second Variety", "Philip K. Dick", "1953"),
    (28554, "wub", "Beyond Lies the Wub", "Philip K. Dick", "1952"),
    (28767, "defenders", "The Defenders", "Philip K. Dick", "1953"),
    (30255, "skull", "The Skull", "Philip K. Dick", "1952"),
    (29579, "watchbird", "Watchbird", "Robert Sheckley", "1953"),
    (29458, "cost-living", "Cost of Living", "Robert Sheckley", "1952"),
    (29509, "warm", "Warm", "Robert Sheckley", "1953"),
    (31979, "tunnel", "The Tunnel Under the World", "Frederik Pohl", "1955"),
    (51233, "marching-morons", "The Marching Morons", "C. M. Kornbluth", "1951"),
    (19445, "omnilingual", "Omnilingual", "H. Beam Piper", "1957"),
    (31501, "sensitive-man", "The Sensitive Man", "Poul Anderson", "1954"),
    (51361, "birds-feather", "Birds of a Feather", "Robert Silverberg", "1950s"),
    (25713, "judas-valley", "The Judas Valley", "Robert Silverberg", "1950s"),
    (50940, "wailing-wall", "Wailing Wall", "Roger Dee", "1950s"),
    (32077, "breeder-reaction", "Breeder Reaction", "Winston K. Marks", "1950s"),
    (24091, "despoilers", "Despoilers of the Golden Empire", "Randall Garrett", "1950s"),
    (28698, "crystal-crypt", "The Crystal Crypt", "Philip K. Dick", "1954"),
    (29548, "warrior-race", "Warrior Race", "Robert Sheckley", "1952"),
    (29525, "leech", "The Leech", "Robert Sheckley", "1952"),
    (33854, "foolish-question", "Ask a Foolish Question", "Robert Sheckley", "1953"),
]
STORIES_HOLDOUT = [
    (32522, "mr-spaceship", "Mr. Spaceship", "Philip K. Dick", "1953"),
    (31516, "eyes-have-it", "The Eyes Have It", "Philip K. Dick", "1953"),
    (40964, "tony-beetles", "Tony and the Beetles", "Philip K. Dick", "1953"),
    (28644, "beyond-door", "Beyond the Door", "Philip K. Dick", "1954"),
    (29446, "still-waters", "Beside Still Waters", "Robert Sheckley", "1953"),
    (29445, "hour-battle", "The Hour of Battle", "Robert Sheckley", "1953"),
    (50835, "luckiest-man", "The Luckiest Man in Denv", "C. M. Kornbluth", "1952"),
    (29908, "adventurer", "The Adventurer", "C. M. Kornbluth", "1953"),
    (25627, "hunted-heroes", "The Hunted Heroes", "Robert Silverberg", "1950s"),
    (25035, "happy-unfortunate", "The Happy Unfortunate", "Robert Silverberg", "1950s"),
    (49165, "brightside", "Brightside Crossing", "Alan E. Nourse", "1950s"),
    (30251, "disqualified", "Disqualified", "Charles L. Fontenay", "1950s"),
    (22239, "security", "Security", "Poul Anderson", "1953"),
    (41562, "hanging-stranger", "The Hanging Stranger", "Philip K. Dick", "1953"),
    (32832, "piper-woods", "Piper in the Woods", "Philip K. Dick", "1953"),
    (29132, "gun", "The Gun", "Philip K. Dick", "1952"),
    (32154, "variable-man", "The Variable Man", "Philip K. Dick", "1953"),
]
N_STORY_DEV, N_STORY_HOLDOUT = 16, 14


def strip_tags(raw: str) -> str:
    """Drop PLOS XML tags (<p>, <italic>, ...) if the introduction has any."""
    return re.sub(r"<[^>]+>", "", raw)


def clip_intro(text: str, target_words: int = INTRO_TARGET) -> str:
    """Whole sentences from the start, stopping after the one reaching the target."""
    return clip_sentences(" ".join(text.split()), target_words=target_words)


def eligible_date(publication_date: str) -> bool:
    """PLOS record predates ChatGPT (strictly before 2022-11-30)."""
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", publication_date or "")) \
        and publication_date[:10] < CHATGPT_RELEASE


_YEAR = re.compile(r"^(\d{4})$")
_DECADE = re.compile(r"^(\d{4})s$")


def normalize_date(year: str) -> tuple[str, str]:
    """Return (ISO date, approximation note). Decade-only years become <decade start>-01-01."""
    m = _DECADE.match(year or "")
    if m:
        return f"{m.group(1)}-01-01", f"year approximate: {year}"
    if _YEAR.match(year or ""):
        return f"{year}-01-01", ""
    return "", ""


def doi_slug(doi: str) -> str:
    return doi.removeprefix("10.1371/").replace(".", "-")


def known_dois_from_rows(rows: list[dict]) -> set[str]:
    found = set()
    for row in rows:
        found |= set(re.findall(r"10\.1371/[^\s),;\"]+", row.get("source", "")))
    return {d.rstrip(".,;)") for d in found}


def known_dois_from_repo(*extra: str) -> set[str]:
    """DOIs already used in any corpus (read names/provenance only, never texts)."""
    found = set()
    for name in ("corpus", "corpus_fresh", "corpus_fresh_2", *extra):
        path = HERE / name / "human_sources.csv"
        if not path.exists():
            continue
        with path.open(encoding="utf-8", newline="") as fh:
            found |= known_dois_from_rows(list(csv.DictReader(fh)))
    return found


def round_robin_split(docs: list[dict], n_dev: int) -> tuple[list[dict], list[dict]]:
    """Date-sorted round robin so both splits span all years (disjoint by construction)."""
    ordered = sorted(docs, key=lambda d: (d["date"], d["doi"]))
    dev_idx = set(range(0, len(ordered), 2))
    need = n_dev - len(dev_idx)
    if need > 0:
        dev_idx |= set(range(1, 2 * need, 2))
    return [d for i, d in enumerate(ordered) if i in dev_idx], \
        [d for i, d in enumerate(ordered) if i not in dev_idx]


def fiction_excerpts(raw: str, rng: random.Random, n: int) -> list[str]:
    """Non-overlapping paragraph runs in the 350-550 word window.

    Same rules as extract_extra_human.excerpts (middle 80% of the book, whole
    paragraphs, dialogue balance quoted < 40, 5-paragraph exclusion zones) but
    accumulating to FIC_LO instead of excerpts' hardcoded 300-word floor, so
    accepted runs land in the plan's 350-550 target instead of clustering at 300.
    """
    if words(raw) < 1000:
        return []
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", book_body(raw))]
    if len(paras) < 10:
        return []
    lo_i, hi_i = int(len(paras) * 0.1), int(len(paras) * 0.9)
    used: list[tuple[int, int]] = []
    found: list[str] = []
    for _ in range(600):
        if len(found) >= n:
            break
        i = rng.randrange(lo_i, hi_i)
        if any(a - 5 <= i <= b + 5 for a, b in used):
            continue
        j, parts, count = i, [], 0
        while j < hi_i and count < FIC_LO:
            p = paras[j]
            if p and not re.fullmatch(r"(?:CHAPTER|PART|BOOK|EPILOGUE)\b.*|[IVXLC]+\.?|[A-Z .,'-]{3,}", p):
                parts.append(p)
                count += words(p)
            j += 1
        text = "\n\n".join(parts)
        quoted = text.count("\u201c") + text.count('"')
        if FIC_LO <= count <= FIC_HI and quoted < 40:
            used.append((i, j))
            found.append(text)
    return found


def write_human_sources(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)


def select_holdout2(pool: list[dict], n: int, seed: int) -> list[dict]:
    """First `n` of the seed-shuffled pool (shuffled copy; the input is untouched)."""
    if len(pool) < n:
        raise SystemExit(f"only {len(pool)}/{n} PLOS intros accepted; widen queries")
    shuffled = list(pool)
    random.Random(seed).shuffle(shuffled)
    return shuffled[:n]


def plos_search(query: str, band: str, rows: int = PLOS_ROWS) -> list[dict]:
    params = urllib.parse.urlencode({
        "q": query, "fq": ["doc_type:full", f"publication_date:{_BANDS[band]}"],
        "fl": "id,title_display,author_display,publication_date,introduction",
        "rows": rows, "wt": "json",
    }, doseq=True)
    return fetch_json(f"https://api.plos.org/search?{params}")["response"]["docs"]


def fetch_pg(num: int) -> str:
    """Project Gutenberg plain text, cached on disk (raises on HTTP errors)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"pg{num}.txt"
    if not path.exists():
        url = f"https://www.gutenberg.org/cache/epub/{num}/pg{num}.txt"
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as response:
            path.write_bytes(response.read())
    return path.read_text(encoding="utf-8", errors="replace")


def collect_plos(known: set[str], rows: int = PLOS_ROWS) -> list[dict]:
    pool: list[dict] = []
    seen = set(known)
    for label, query, band in PLOS_QUERIES:
        try:
            docs = plos_search(query, band, rows)
        except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError) as exc:
            print(f"PLOS query {label!r} failed: {exc}", file=sys.stderr)
            raise SystemExit(f"PLOS download failed on {label!r}: {exc}")
        for doc in docs:
            doi = doc.get("id", "")
            intro = doc.get("introduction") or ""
            intro = " ".join(intro) if isinstance(intro, list) else intro
            intro = strip_tags(" ".join(intro.split()))
            date = str(doc.get("publication_date", ""))[:10]
            if doi in seen or not eligible_date(date) or words(intro) < MIN_INTRO_WORDS:
                continue
            seen.add(doi)
            authors = doc.get("author_display") or ["unknown"]
            title = str(doc.get("title_display", ""))[:70]
            pool.append({"doi": doi, "date": date, "text": clip_intro(intro), "source": {
                "date": date,
                "source": f"PLOS: https://doi.org/{doi} ({title}; {authors[0]} et al.), "
                          "excerpt from the article introduction",
                "license": "CC BY 4.0", "notes": "targeted set", "writer": "native"}})
    return pool


def collect_books(entries: list[tuple], quota: int, per_book: int, rng: random.Random,
                  kind: str) -> list[tuple[str, str, dict]]:
    out: list[tuple[str, str, dict]] = []
    for num, slug, title, author, year in entries:
        if len(out) >= quota * per_book:
            break
        iso_date, approx = normalize_date(year)
        if not iso_date:
            raise SystemExit(f"{kind}: bad year {year!r} for PG #{num} ({slug})")
        try:
            raw = fetch_pg(num)
        except (urllib.error.URLError, OSError) as exc:
            print(f"PG {num} ({slug}) download failed, skipped: {exc}", file=sys.stderr)
            continue
        if words(raw) < (2000 if per_book > 1 else 800):
            print(f"PG {num} ({slug}) too short, skipped", file=sys.stderr)
            continue
        body = book_body(raw)
        found = fiction_excerpts(body, rng, per_book)
        if len(found) < per_book:
            print(f"PG {num} ({slug}) yielded {len(found)}/{per_book} excerpts, skipped",
                  file=sys.stderr)
            continue
        for k, text in enumerate(found, 1):
            name = f"fiction__{slug}-{k}.txt" if per_book > 1 else f"fiction__{slug}.txt"
            source = f"Project Gutenberg #{num}: {title}, {author} (excerpt)"
            if approx:
                source += f"; {approx}"
            out.append((name, text, {
                "date": iso_date,
                "source": source,
                "license": "Public domain (US)",
                "notes": f"targeted set; first published {year}", "writer": "native"}))
    if len(out) < quota * per_book:
        raise SystemExit(f"{kind}: only {len(out)}/{quota * per_book} excerpts; add candidates")
    return out[:quota * per_book]


def write_set(folder: Path, split: str, items: list[tuple[str, str, dict]]) -> list[dict]:
    (folder / "human").mkdir(parents=True, exist_ok=True)
    names = [name for name, _, _ in items]
    assert len(set(names)) == len(names), f"duplicate file names in {split}"
    rows = []
    for name, text, source in items:
        (folder / "human" / name).write_text(text + "\n", encoding="utf-8")
        rows.append({"file": f"human/{name}", **source})
    write_human_sources(folder / "human_sources.csv", rows)
    return rows


def word_stats(texts: list[str]) -> tuple[int, float, int]:
    counts = sorted(words(t) for t in texts)
    return counts[0], counts[len(counts) // 2], counts[-1]


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--only", choices=["plos", "novels", "stories"], default=None)
    ap.add_argument("--holdout2", type=Path, default=None, metavar="DIR",
                      help="blind confirmation set: 40 PLOS intros into DIR (no dev split)")
    ap.add_argument("--seed", type=int, default=20261213, help="shuffle seed for --holdout2")
    ap.add_argument("--plos-rows", type=int, default=PLOS_ROWS, help="records per PLOS query")
    args = ap.parse_args()

    if args.holdout2 is not None:
        known = known_dois_from_repo("corpus_targeted_dev", "corpus_targeted_holdout")
        pool = collect_plos(known, rows=args.plos_rows)
        chosen = select_holdout2(pool, 40, args.seed)
        items = [(f"academic__plos-{doi_slug(d['doi'])}.txt", d["text"], d["source"]) for d in chosen]
        write_set(args.holdout2, "holdout", items)
        dates = sorted(d["date"] for d in chosen)
        print(f"holdout2: 40 PLOS intros, dates {dates[0]}..{dates[-1]}")
        return

    known = known_dois_from_repo()
    dev_items: list[tuple[str, str, dict]] = []
    hold_items: list[tuple[str, str, dict]] = []

    if args.only in (None, "plos"):
        pool = collect_plos(known)
        if len(pool) < 90:
            raise SystemExit(f"only {len(pool)}/90 PLOS intros accepted; widen queries")
        dev_docs, hold_docs = round_robin_split(pool, 50)
        for docs, items in ((dev_docs, dev_items), (hold_docs, hold_items)):
            for d in docs[:50 if items is dev_items else 40]:
                items.append((f"academic__plos-{doi_slug(d['doi'])}.txt", d["text"], d["source"]))

    if args.only in (None, "novels"):
        rng = random.Random(SEED_NOVELS)
        dev_items += collect_books(NOVELS_DEV, N_NOVEL_DEV, 2, rng, "novels/dev")
        hold_items += collect_books(NOVELS_HOLDOUT, N_NOVEL_HOLDOUT, 2, rng, "novels/holdout")

    if args.only in (None, "stories"):
        rng = random.Random(SEED_STORIES)
        dev_items += collect_books(STORIES_DEV, N_STORY_DEV, 1, rng, "stories/dev")
        hold_items += collect_books(STORIES_HOLDOUT, N_STORY_HOLDOUT, 1, rng, "stories/holdout")

    if args.only is None:
        assert len(dev_items) == 100 and len(hold_items) == 80, (len(dev_items), len(hold_items))
        write_set(DEV, "dev", dev_items)
        write_set(HOLDOUT, "holdout", hold_items)

    for folder, items in ((DEV, dev_items), (HOLDOUT, hold_items)):
        for genre in ("academic", "fiction"):
            texts = [t for name, t, _ in items if name.startswith(f"{genre}__")]
            if texts:
                lo, med, hi = word_stats(texts)
                print(f"{folder.name}/{genre}: n={len(texts)} words min/med/max={lo}/{med}/{hi}")
    if CACHE.exists():
        size = sum(p.stat().st_size for p in CACHE.rglob("*") if p.is_file())
        print(f"cache {CACHE}: {size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
