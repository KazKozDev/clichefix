"""Source fetchers, cleaning and mirror prompts for the reserve pool build.
eval/build_pool.py owns orchestration (files, CSVs, prompt sheet, CLI).
Nothing under eval/corpus* is touched.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from build_wp_set import detokenize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
POOL = ROOT / "eval" / "pool"
WP_CACHE = HERE / "results" / "cache_targeted" / "writingprompts"
SEED = 20261213
SLICES = 6
PER_SLICE_PER_GENRE = 12
GENRE_TOTAL = PER_SLICE_PER_GENRE * SLICES
MIN_W, MAX_W, TARGET_W = 300, 600, 450
UA = {"User-Agent": "clichefix-eval/1.0 (research corpus builder; contact via repo)"}
MODELS = ["gpt", "claude", "grok", "gemini", "deepseek"]
ARTIFACT_RE = re.compile(r" (?:[,.!?;:])(?!\d)|``|''")
MARKUP_RE = re.compile(r"<[a-z/][^>]*>|\(|!\[|```")
SOURCE_FIELDS = ["file", "date", "source", "license", "notes", "writer"]
GENRES = ("academic", "business", "docs", "fiction", "social")

_PLOS_QUERIES = ["coral bleaching thermal stress","lactic acid bacteria fermented dairy",
 "dengue transmission coastal","rice salinity tolerance","monarch migration milkweed corridor",
 "soil carbon warming experiment","sleep deprivation memory consolidation",
 "probiotic gut inflammation trial","mangrove restoration carbon storage",
 "air pollution childhood asthma city","honeybee pesticide navigation",
 "antibiotic resistance hospital wastewater","urban heat mortality elderly",
 "seagrass fish nursery habitat","drought maize yield smallholder",
 "maternal nutrition birth weight","bird migration stopover habitat",
 "vaccine hesitancy social network","salmon migration dam passage",
 "microbiome obesity transplant","forest canopy light competition",
 "wildfire smoke birth weight","oyster reef restoration fishery",
 "glacier retreat water supply","bilingualism executive attention aging",
 "microplastic bivalve estuary","amphibian acoustic monitoring wetland",
 "bark beetle outbreak forest","wildflower bee farmland abundance",
 "snowmelt streamflow mountain basin"]

_PLOS_BANDS = ["[2014-01-01T00:00:00Z TO 2017-12-31T23:59:59Z]",
 "[2018-01-01T00:00:00Z TO 2020-12-31T23:59:59Z]",
 "[2021-01-01T00:00:00Z TO 2021-12-31T23:59:59Z]"]

def normalize_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())[:200]

def strip_tags(raw: str) -> str:
    text = html.unescape(raw)
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def fix_artefacts(text: str) -> str:
    text = re.sub(r"(\d) \. (\d)", r"\1.\2", text)
    for suf in ("n't", "'s", "'re", "'ve", "'ll", "'d", "'m"):
        text = re.sub(r"(\w) " + re.escape(suf) + r"\b", r"\1" + suf, text)
    text = re.sub(r"(\w) - (\w)", r"\1-\2", text)
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)
    text = re.sub(r"``+", '"', text)
    text = re.sub(r"''+", '"', text)
    return re.sub(r"\s+", " ", text).strip()

def _match(text: str, i: int, op: str, cl: str) -> int | None:
    if i >= len(text) or text[i] != op:
        return None
    depth, j = 0, i
    while j < len(text):
        if text[j] == op:
            depth += 1
        elif text[j] == cl:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return None

def _end_after(text: str, j: int) -> int | None:
    for op, cl in (("(", ")"), ("[", "]")):
        k = _match(text, j, op, cl)
        if k is not None:
            return k
    return None

def _strip_md_spans(text: str) -> str:
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        img = ch == "!" and i + 1 < n and text[i + 1] == "["
        if img or ch == "[":
            j = _match(text, i + 1 if img else i, "[", "]")
            k = _end_after(text, j) if j is not None else None
            if k is not None:
                if not img:
                    out.append(_strip_md_spans(text[(i + 1):(j - 1)]))
                i = k
                continue
        out.append(ch)
        i += 1
    return "".join(out)

def clean_text(raw: str) -> str:
    # Preserve paragraph breaks: handle line types before flattening
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    # refs and alerts
    text = re.sub(r"(?m)^\s*\[[^\[\]]+\]:\s*\S+.*$", "", text)
    text = re.sub(r"\[!(?:WARNING|NOTE|TIP|IMPORTANT|CAUTION)\]", "", text)
    # process each paragraph separately
    paras = re.split(r"\n{2,}", text)
    out_paras = []
    for para in paras:
        para = strip_tags(para)
        para = _strip_md_spans(para)
        para = re.sub(r"\[([^\[\]]+)\]\[[^\[\]]*\]", r"\1", para)
        para = re.sub(r"`+", "", para)
        para = re.sub(r"(?m)^\s*>\s?", "", para)
        para = re.sub(r"(?m)^\s*[-*+]\s+", "", para)
        para = fix_artefacts(para)
        if para:
            out_paras.append(para)
    return "\n\n".join(out_paras).strip()

def para_clean(raw: str) -> str:
    """Preserve paragraph breaks: CRLF/CR -> LF, blank line stays, headings/lists own lines."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    paras = re.split(r"\n{2,}", text)
    out_paras = []
    for para in paras:
        lines = [re.sub(r"[ \t]{2,}", " ", ln).rstrip() for ln in para.split("\n")]
        lines = [ln for ln in lines if ln.strip()]
        if not lines:
            continue
        out_paras.append("\n".join(lines))
    return "\n\n".join(out_paras).strip()

def clip_sentences(text: str, target_words: int = TARGET_W) -> str:
    # paragraph-aware: clip within paragraphs, keeping break markers
    paras = text.split("\n\n")
    out_paras, count = [], 0
    for para in paras:
        sentences = re.split(r"(?<=[.!?])\s+", para)
        buf = []
        for s in sentences:
            buf.append(s)
            count += len(s.split())
            if count >= target_words:
                out_paras.append(" ".join(buf))
                return "\n\n".join(out_paras)
        out_paras.append(" ".join(buf))
        if count >= target_words:
            break
    return "\n\n".join(out_paras)

def in_range(text: str) -> bool:
    return MIN_W <= len(text.split()) <= MAX_W

def clean_enough(text: str) -> bool:
    return not MARKUP_RE.search(text)

def word_stats(texts: list[str]) -> tuple[int, int, int]:
    counts = sorted(len(t.split()) for t in texts)
    return counts[0], counts[len(counts) // 2], counts[-1]


def known_keys(*extra: Path) -> set[str]:
    folders = [ROOT / "eval" / name / "human"
               for name in ("corpus", "corpus_targeted_dev", "corpus_wp_dev")] + list(extra)
    found: set[str] = set()
    for folder in folders:
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.txt")):
            found.add(normalize_key(path.read_text(encoding="utf-8", errors="replace")))
    return found

def has_overlap(text: str, known: set[str]) -> bool:
    key = normalize_key(text)
    return any(key.startswith(k) or k.startswith(key) for k in known)

def ngram_overlap_count(prompt: str, human: str, n: int = 4) -> int:
    p = prompt.lower().split()
    h = human.lower().split()
    grams = {tuple(p[i:i + n]) for i in range(len(p) - n + 1)}
    return sum(1 for i in range(len(h) - n + 1) if tuple(h[i:i + n]) in grams)


def fetch_json(url: str, headers: dict | None = None) -> object:
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))

def fetch_text(url: str, headers: dict | None = None) -> str:
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=90) as response:
        return response.read().decode("utf-8", errors="replace")

def _gh_headers() -> dict:
    try:
        token = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=20).strip()
    except (OSError, subprocess.CalledProcessError):
        token = ""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"token {token}"
    return headers

def _iso_date(value) -> str:
    if value is None:
        return ""
    try:
        return str(datetime.fromtimestamp(int(value), tz=UTC).date())
    except (ValueError, TypeError, OSError):
        pass
    s = str(value)
    return s[:10] if re.match(r"\d{4}-\d{2}-\d{2}", s) else ""


def plos_source() -> list[tuple[str, str, dict]]:
    out: list[tuple[str, str, dict]] = []
    seen: set[str] = set()
    for band_i, query in enumerate(_PLOS_QUERIES):
        params = urllib.parse.urlencode(
            {"q": query, "fq": ["doc_type:full",
             f"publication_date:{_PLOS_BANDS[band_i % 3]}"],
             "fl": "id,title_display,author_display,publication_date,introduction",
             "rows": 40, "wt": "json"}, doseq=True)
        try:
            docs = fetch_json(f"https://api.plos.org/search?{params}")["response"]["docs"]
        except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError) as exc:
            print(f"PLOS query {query!r} failed: {exc}", file=__import__("sys").stderr)
            continue
        for doc in docs:
            doi = doc.get("id", "")
            intro = doc.get("introduction") or ""
            intro = " ".join(intro) if isinstance(intro, list) else intro
            date = str(doc.get("publication_date", ""))[:10]
            if doi in seen or not date or len(strip_tags(intro).split()) < 400:
                continue
            seen.add(doi)
            text = clip_sentences(clean_text(intro))
            if not in_range(text) or not clean_enough(text):
                continue
            authors = doc.get("author_display") or ["unknown"]
            title = str(doc.get("title_display", ""))[:70]
            meta = {"date": date, "license": "CC BY 4.0", "writer": "native",
                    "source": f"PLOS: https://doi.org/{doi} ({title}; {authors[0]} et al.), "
                              "excerpt from the article introduction",
                    "notes": "reserve pool; read once, never tune on it", "topic": title}
            out.append((f"academic__plos-{doi.removeprefix('10.1371/').replace('.', '-')}.txt",
                        text, meta))
            if len(out) >= GENRE_TOTAL * 4:
                return out
    return out

def docs_source() -> list[tuple[str, str, dict]]:
    q = "created:2015-01-01..2021-12-31 stars:30..5000 license:mit"
    params = urllib.parse.urlencode({"q": q, "per_page": 100, "sort": "stars", "order": "desc"})
    headers = _gh_headers()
    repos: list[dict] = []
    for page in range(1, 13):
        try:
            data = fetch_json(
                f"https://api.github.com/search/repositories?{params}&page={page}", headers=headers)
        except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError) as exc:
            print(f"GitHub page {page} failed: {exc}", file=__import__("sys").stderr)
            break
        repos += [it for it in data.get("items", []) if it.get("license", {}).get("spdx_id") == "MIT"]
        if len(repos) >= GENRE_TOTAL * 8:
            break
    out: list[tuple[str, str, dict]] = []
    for repo in repos:
        if len(out) >= GENRE_TOTAL * 2:
            break
        full = repo["full_name"]
        try:
            readme = fetch_json(f"https://api.github.com/repos/{full}/readme", headers=headers)
            raw = fetch_text(readme["download_url"])
        except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError):
            continue
        text = clip_sentences(clean_readme(raw))
        if not in_range(text) or not clean_enough(text) or not is_english(text):
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", full.lower()).strip("-")
        meta = {"date": str(repo["created_at"])[:10],
                "source": f"GitHub README of https://github.com/{full} "
                          f"(branch {repo.get('default_branch', 'main')}), text by the repository authors",
                "license": "MIT (repository license; README text by the repository authors)",
                "notes": f"stars={repo['stargazers_count']}; path=README.md",
                "writer": "native", "topic": full,
                "description": repo.get("description") or ""}
        out.append((f"docs__{slug}.txt", text, meta))
    return out

def fed_source() -> list[tuple[str, str, dict]]:
    out: list[tuple[str, str, dict]] = []
    for year in range(2005, 2022):
        if len(out) >= GENRE_TOTAL * 4:
            break
        try:
            index = fetch_text(f"https://www.federalreserve.gov/newsevents/speech/{year}-speeches.htm")
        except (urllib.error.URLError, OSError):
            continue
        links = sorted(set(re.findall(r'href="((?:/)?newsevents/speech/[a-z]+\d+[a-z]?\.htm)"', index)))
        for link in links:
            if len(out) >= GENRE_TOTAL * 4:
                break
            url = "https://www.federalreserve.gov" + (link if link.startswith("/") else "/" + link)
            try:
                page = fetch_text(url)
            except (urllib.error.URLError, OSError):
                continue
            seg = page[page.find('<div id="article">'):]
            start = seg.find("col-xs-12 col-sm-4")
            start = seg.find("</div>", start) + 6 if start >= 0 else 0
            end = seg.find("Last Update")
            if end < 0:
                end = seg.find("footer")
            text = clip_sentences(fix_artefacts(strip_tags(seg[start:end] if end >= 0 else seg[start:])))
            if not in_range(text) or not clean_enough(text):
                continue
            title_m = re.search(r"<h3 class='title'><em>(.*?)</em>", page, re.DOTALL)
            date_m = re.search(r"<p class='article__time'>(.*?)</p>", page, re.DOTALL)
            speaker_m = re.search(r'<a href="/aboutthefed/bios/[^"]+">(.*?)</a>', page, re.DOTALL)
            title = strip_tags(title_m.group(1)) if title_m else link
            date = str(year)
            if date_m:
                raw_date = strip_tags(date_m.group(1)).strip()
                for fmt in ("%B %d, %Y", "%Y-%m-%d"):
                    try:
                        date = datetime.strptime(raw_date, fmt).date().isoformat()
                        break
                    except ValueError:
                        continue
            speaker = strip_tags(speaker_m.group(1)) if speaker_m else "Federal Reserve"
            slug = re.sub(r"[^a-z0-9]+", "-", link).strip("-")
            meta = {"date": date,
                    "source": f"Federal Reserve Board speech: {url} ({title}, {speaker})",
                    "license": "Public domain (US government work)",
                    "notes": "excerpt of a spoken speech text",
                    "writer": "native", "topic": title}
            out.append((f"business__fed-{slug}.txt", text, meta))
    return out

def fiction_source() -> list[tuple[str, str, dict]]:
    src = WP_CACHE / "writingprompts" / "train.wp_source"
    tgt = WP_CACHE / "writingprompts" / "train.wp_target"
    if not src.exists() or not tgt.exists():
        raise SystemExit("WritingPrompts train split not cached")
    chosen: list[tuple[str, str, dict]] = []
    seen: set[str] = set()
    with src.open(encoding="utf-8") as fs, tgt.open(encoding="utf-8") as ft:
        for prompt_line, story_line in zip(fs, ft):
            if len(chosen) >= GENRE_TOTAL * 3:
                break
            story = clip_sentences(detokenize_fiction(clean_text(story_line)))
            if not in_range(story) or not clean_enough(story):
                continue
            key = normalize_key(story)
            if key in seen:
                continue
            seen.add(key)
            prompt = re.sub(r"^\s*\[\s*WP\s*\]\s*", "", prompt_line).strip()
            slug = re.sub(r"[^a-z0-9]+", "-", prompt.lower()).strip("-")[:60] or "story"
            meta = {"date": "pre-2017", "license": "Reddit content, research use",
                    "source": f"WritingPrompts, Fan et al. 2018 (Reddit pre-2017); prompt: {prompt[:120]}",
                    "notes": f"train split, seed {SEED}; {len(story.split())} words",
                    "writer": "native", "topic": prompt}
            chosen.append((f"fiction__{slug}.txt", story, meta))
    return chosen

def social_source() -> list[tuple[str, str, dict]]:
    sites = ["workplace", "academia", "money", "travel", "english", "worldbuilding",
             "writers", "scifi", "movies", "cooking", "diy", "parenting", "gardening"]
    out: list[tuple[str, str, dict]] = []
    seen_ids: set[int] = set()
    for site in sites:
        if len(out) >= GENRE_TOTAL * 2:
            break
        host = f"{site}.stackexchange.com"
        params = urllib.parse.urlencode(
            {"order": "desc", "sort": "votes", "site": site, "filter": "withbody",
             "pagesize": 100, "todate": 1640995199})
        try:
            data = fetch_json(f"https://api.stackexchange.com/2.3/answers?{params}")
        except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError) as exc:
            print(f"StackExchange {site} failed: {exc}", file=__import__("sys").stderr)
            continue
        cand = []
        for item in data.get("items", []):
            if item["answer_id"] in seen_ids:
                continue
            text = clip_sentences(clean_text(item.get("body", "")))
            if in_range(text) and clean_enough(text):
                cand.append((item, text))
        titles: dict[int, str] = {}
        qids = sorted({it.get("question_id", 0) for it, _ in cand} - {0})
        for start in range(0, len(qids), 100):
            ids = ";".join(str(i) for i in qids[start:start + 100])
            try:
                qdata = fetch_json(
                    f"https://api.stackexchange.com/2.3/questions/{ids}?site={site}&filter=withbody")
            except (urllib.error.URLError, OSError, json.JSONDecodeError, KeyError):
                continue
            for q in qdata.get("items", []):
                titles[q["question_id"]] = html.unescape(q.get("title", ""))
        for item, text in cand:
            aid = item["answer_id"]
            seen_ids.add(aid)
            meta = {"date": _iso_date(item.get("creation_date")),
                    "source": f"StackExchange: https://{host}/a/{aid} by "
                              f"{item.get('owner', {}).get('display_name', 'unknown')}, kind=answers",
                    "license": "CC BY-SA 3.0/4.0 (attribution kept here)",
                    "notes": "kind=answers", "writer": "native",
                    "topic": titles.get(item.get("question_id", 0), "")}
            out.append((f"social__se-{aid}.txt", text, meta))
    return out



CURLY_APOS = "\u2019"
STOPWORDS = {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for",
        "with", "as", "at", "by", "from", "is", "are", "was", "were", "be",
        "been", "being", "it", "its", "this", "that", "these", "those", "they", "them",
        "he", "she", "his", "her", "you", "your", "we", "our", "i", "my",
        "me", "him", "us", "their", "there", "here", "what", "when", "where", "which",
        "who", "whom", "whose", "how", "why", "not", "no", "yes", "if", "then",
        "than", "so", "such", "very", "can", "will", "just", "would", "could", "should",
        "may", "might", "must", "shall", "do", "does", "did", "done", "have", "has",
        "had", "having", "over", "under", "again", "once", "while", "about", "into", "through",
        "during", "before", "after", "between", "out", "off", "up", "down", "too",
        "also", "only", "own", "same", "other", "another", "each", "every", "both", "few",
        "more", "most", "nor", "don", "now", "but", "all", "last",
        "some", "see", "review", "associated", "good", "said", "telling", "take", "time", "lot",
        "probably", "newly", "two", "show", "shown",
    }
GENERIC = {
        "used", "using", "use", "uses", "method", "methods", "result", "results", "study", "studies",
        "data", "analysis", "et", "al", "however", "within", "without", "per", "program", "project",
        "free", "https", "com", "org", "io", "net", "www", "http", "html", "img",
        "png", "svg", "npm", "bash", "grid", "scheduler", "style", "coreui",
    }


ENGLISH_STOPWORDS = frozenset({
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for",
        "with", "as", "at", "by", "from", "is", "are", "was", "were", "be",
        "been", "being", "it", "its", "this", "that", "these", "those", "they", "them",
        "he", "she", "his", "her", "your", "we", "our", "i", "my", "me",
        "him", "us", "their", "there", "here", "when", "where", "which", "who", "whom",
        "whose", "how", "why", "not", "no", "yes", "if", "then", "than", "so",
        "such", "very", "can", "will", "just", "would", "could", "should", "may", "might",
        "must", "shall", "do", "does", "did", "done", "have", "has", "had", "having",
        "over", "under", "again", "once", "while", "about", "into", "through", "during", "before",
        "between", "out", "off", "up", "down", "too", "also", "only", "own",
        "same", "other", "another", "each", "every", "both", "few", "more", "most", "nor", "don", "now",
    })


def english_share(text: str) -> float:
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return 0.0
    return sum(1 for w in words if w in ENGLISH_STOPWORDS) / len(words)


def is_english(text: str, floor: float = 0.08) -> bool:
    return english_share(text) >= floor


def clean_readme(raw: str) -> str:
    """README markdown -> plain structured text: headings and list items own lines,
    blank line between blocks, badges/HTML/images/code fences removed."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```[ \t]*$", "", text)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"<[^<>]*>", lambda m: m.group(0).replace("\n", " "), text)

    def inline(s: str) -> str:
        s = re.sub(r"\[[^\]]+\]:\s*https?://\S+", "", s)
        s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
        s = re.sub(r"!\[[^\]]*\]\[[^\]]*\]", "", s)
        s = _strip_md_spans(s)
        s = re.sub(r"\[([^\[\]]+)\]\[[^\[\]]*\]", r"\1", s)
        s = html.unescape(html.unescape(s))
        s = re.sub(r"`+", "", s)
        s = re.sub(r"\\([<>])", r"\1", s)
        s = re.sub(r"(?i)</?(?:b|i|em|strong|code|span|a|font|sub|sup|small|mark|del|ins|u|tt)[^>]*>", "", s)
        s = re.sub(r"<[^>]+>", " ", s)
        return re.sub(r"\s+", " ", s).strip()

    blocks: list[str] = []
    para: list[str] = []
    open_kind: list[str | None] = [None]

    def flush() -> None:
        if para:
            blocks.append(" ".join(para))
            para.clear()
        open_kind[0] = None

    def own_block(line: str, kind: str) -> None:
        if kind in ("list", "table") and open_kind[0] == kind:
            blocks[-1] += "\n" + line
        else:
            flush()
            blocks.append(line)
        open_kind[0] = kind

    for ln in text.split("\n"):
        s = ln.strip()
        if not s:
            flush()
            continue
        if " ## " in s and not s.startswith("#"):
            head, tail = s.split(" ## ", 1)
            head = inline(head)
            if head:
                flush()
                blocks.append(head)
            s = "## " + tail
        if re.match(r"^#{1,6}\s", s):
            c = inline(s)
            if c:
                own_block(c, "head")
            else:
                flush()
            continue
        if re.match(r"^(=+|-+)\s*$", s):
            if para:
                blocks.append("# " + " ".join(para))
                para.clear()
                open_kind[0] = None
            continue
        if re.match(r"^[-*_]{3,}\s*$", s):
            continue
        if re.match(r"^([-*+]|\d+\.)\s+\S", s):
            c = inline(s)
            if c:
                own_block(c, "list")
            continue
        if s.startswith("|"):
            c = inline(s)
            if c:
                own_block(c, "table")
            continue
        if s.startswith(">"):
            s = re.sub(r"^>\s?", "", s)
        s = inline(s)
        if s:
            para.append(s)
    flush()
    return "\n\n".join(b for b in blocks if b).strip()


def detokenize_fiction(text: str) -> str:
    """build_wp_set.detokenize extended to spaced curly quotes/apostrophes.

    Curly joins first (Moses leaves them alone); then the shared detokenizer
    per paragraph so line breaks survive; then restore the sentence-boundary
    space Moses drops when it joins an opening straight quote."""
    text = re.sub(r"(\w)\s*’\s*(s|m|re|ve|ll|d|t)\b", r"\1’\2", text)
    text = re.sub(r"“\s+", "\u201c", text)
    text = re.sub(r"\s+”", "\u201d", text)
    text = re.sub(r"‘\s+", "\u2018", text)
    text = re.sub(r"\s+’(?![\w])", "\u2019", text)
    text = "\n\n".join(detokenize(para) for para in text.split("\n\n"))
    return re.sub(r'([.!?,;:])"([A-Za-z])', r'\1" \2', text)


def make_topic(text: str) -> str:
    """Short neutral topic in plain words (5-15), no titles/authors/brackets,
    no cut-off words, no 4-gram overlap with the text."""
    words = re.findall(r"[a-z]+", text.lower())
    hset = {tuple(words[i:i + 4]) for i in range(max(0, len(words) - 3))}
    freq: dict[str, int] = {}
    first: dict[str, int] = {}
    for i, w in enumerate(words):
        if len(w) >= 3 and w not in STOPWORDS and w not in GENERIC:
            freq[w] = freq.get(w, 0) + 1
            first.setdefault(w, i)
    ranked = sorted(freq, key=lambda w: (-freq[w], first[w]))
    pool = sorted(set(ranked[:40]), key=lambda w: first[w])
    out: list[str] = []
    for w in pool:
        if len(out) >= 15:
            break
        if len(out) >= 3 and tuple(out[-3:] + [w]) in hset:
            continue
        out.append(w)
    while out and len(out[-1]) < 3:
        out.pop()
    return " ".join(out[:15])

def mirror_prompt(genre: str, text: str, source: dict) -> str:
    """Neutral 5-15 word topic written from the text subject; same rule all genres."""
    topic = make_topic(text) or genre
    if genre == "academic":
        return f"Write the introduction of a scientific research article (about 450 words) on: {topic}."
    if genre == "business":
        return f"Write the text of a public address in the style of a Federal Reserve Board speech (about 450 words) on: {topic}."
    if genre == "docs":
        return f"Write the README for an open-source software project (about 450 words) about: {topic}."
    if genre == "fiction":
        end = "" if topic.endswith((".", "!", "?", '"')) else "."
        return f"Write a short story (about 450 words) for this prompt: {topic}{end}"
    if genre == "social":
        q = topic or "a practical everyday question"
        return f"Write a Stack Exchange answer (about 450 words) to this question: {q}."
    return f"Write a {MIN_W}-{MAX_W} word text in the {genre} genre on: {topic}."


def assign_models(rows: list[dict]) -> list[dict]:
    return [{**row, "model": MODELS[i % len(MODELS)]} for i, row in enumerate(rows)]
