"""MIT slop-score phrases and slop-chop tells as weight-2 markers, scaled by mode.

The default run reads dev only. `--holdout` scores frozen floors and prints them.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import regex
from evallib import CORPUS, ROOT, auc, load_docs

from clichefix import analyze
from clichefix.models import Match
from clichefix.modes import apply_mode
from clichefix.scoring import FICTION_NOTICEABLE_AT, NOTICEABLE_AT, score_matches

WEIGHT = 2
FLOORS = (1, 2, 3)
AUC_GAIN, MODEL_GAIN, HUMAN_RISE, GENRE_DROP = 0.01, 5, 1, 0.01
FROZEN: dict[str, int | None] = {"slop-score": None, "slop-chop": None}
CANDIDATES = (("slop-score", "grams", "phrasal"), ("slop-chop", "pats", "structural"))
_SCORE = ROOT / "results/cache_targeted/slop-score"
BIGRAMS, TRIGRAMS = _SCORE / "slop_list_bigrams.json", _SCORE / "slop_list_trigrams.json"
PATTERNS = ROOT / "results/cache_targeted/slop-chop/flag_patterns.json"
TARGETED = ROOT / "corpus_targeted_dev"
_PHRASE_FILES = {"slop_list_bigrams.json", "slop_list_trigrams.json"}
_FORBIDDEN = ("corpus_fresh", "corpus_wp", "corpus_targeted_holdout")
_WORD, _TOKEN = re.compile(r"[A-Za-z']+"), re.compile(r"[A-Za-z0-9']+")
_GO_HEX = re.compile(r"\\x\{([0-9A-Fa-f]+)\}")
@dataclass
class Row:
    label: str
    genre: str
    mode: str
    words: int
    tokens: int
    base: int
    matches: list
    signals: list
    grams: dict[str, int]
    pats: dict[str, int]
    overlap: int = 0
@dataclass
class Stats:
    human_flags: int
    model_flags: int
    human_n: int
    model_n: int
    auc: float | None
    genre_auc: dict[str, float | None]
def tokens(text: str) -> list[str]:
    """Letter words in order. A number is a barrier so a phrase cannot jump it."""
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    out = []
    for match in _TOKEN.finditer(text):
        word = match.group().lower()
        out.append(word if _WORD.fullmatch(word) else "\x00")
    return out
def word_count(words: list[str]) -> int:
    return sum(word != "\x00" for word in words)
def ngram_hits(words: list[str], wanted: set[tuple[str, ...]]) -> dict[str, int]:
    """Each listed n-gram counts. A listed bigram inside a listed trigram counts again."""
    hits: dict[str, int] = {}
    for size in (2, 3):
        for index in range(max(len(words) - size + 1, 0)):
            gram = tuple(words[index:index + size])
            if gram not in wanted:
                continue
            marker_id = "slop:" + " ".join(gram)
            hits[marker_id] = hits.get(marker_id, 0) + 1
    return hits
def overlap_spans(words: list[str], wanted: set[tuple[str, ...]]) -> int:
    """Trigram spans that also contain a listed bigram. Scoring still counts both."""
    count = 0
    for index in range(max(len(words) - 2, 0)):
        gram = tuple(words[index:index + 3])
        if gram in wanted and (gram[:2] in wanted or gram[1:] in wanted):
            count += 1
    return count
def python_pattern(pattern: str) -> str:
    """Go `\\x{...}` is not a Python escape. The character it names is the same tell."""
    return _GO_HEX.sub(lambda match: chr(int(match.group(1), 16)), pattern)
def compile_patterns(raw: dict[str, str]) -> tuple[list[tuple[str, regex.Pattern]], int]:
    compiled, skipped = [], 0
    for name, pattern in raw.items():
        try:
            compiled.append(("chop:" + name, regex.compile(python_pattern(pattern))))
        except regex.error:
            skipped += 1
    return compiled, skipped
def regex_hits(text: str, patterns: list) -> dict[str, int]:
    hits = {}
    for name, pattern in patterns:
        count = sum(1 for _ in pattern.finditer(text))
        if count:
            hits[name] = count
    return hits
def rate(hits: int, words: int) -> float:
    return hits * 1000 / words if words else 0.0
def kept(human_rate: float, model_rate: float, ratio: float) -> bool:
    if model_rate <= 0 or human_rate > model_rate:
        return False
    return human_rate == 0 or model_rate / human_rate >= ratio
def extra_matches(hits: dict[str, int], category: str, weight: int = WEIGHT) -> list[Match]:
    found: list[Match] = []
    start = 0
    for marker_id, count in hits.items():
        if marker_id.startswith("det-"):
            raise ValueError(marker_id)
        found.extend(Match(
            marker_id, category, category, start + i, start + i + 1, marker_id, weight, "",
        ) for i in range(count))
        start += count
    return found
def rescore(row: Row, hits: dict[str, int], category: str) -> int:
    extras = extra_matches(hits, category)
    if not extras:
        return row.base
    scaled = apply_mode(extras, row.mode)
    score, _, _ = score_matches([*row.matches, *scaled], row.words, row.signals)
    return score
def _cut(mode: str) -> int:
    return FICTION_NOTICEABLE_AT if mode == "fiction" else NOTICEABLE_AT
def summarize(rows: list[Row], scores: list[int]) -> Stats:
    paired = list(zip(rows, scores, strict=True))
    def take(label: str, genre: str | None = None) -> list[float]:
        return [float(score) for row, score in paired
                if row.label == label and (genre is None or row.genre == genre)]
    def flags(label: str) -> int:
        return sum(row.label == label and score >= _cut(row.mode) for row, score in paired)
    genres = sorted({row.genre for row in rows})
    return Stats(
        flags("human"), flags("llm"),
        sum(row.label == "human" for row in rows), sum(row.label == "llm" for row in rows),
        auc(take("llm"), take("human")),
        {genre: auc(take("llm", genre), take("human", genre)) for genre in genres},
    )
def _guards_ok(base: Stats, trial: Stats) -> bool:
    if trial.human_flags > base.human_flags + HUMAN_RISE:
        return False
    for genre, base_auc in base.genre_auc.items():
        trial_auc = trial.genre_auc.get(genre)
        if base_auc is not None and trial_auc is not None and trial_auc < base_auc - GENRE_DROP:
            return False
    return True
def dev_passes(base: Stats, trial: Stats) -> tuple[bool, frozenset[str]]:
    branches = set()
    if base.auc is not None and trial.auc is not None and trial.auc >= base.auc + AUC_GAIN:
        branches.add("auc")
    if trial.model_flags >= base.model_flags + MODEL_GAIN:
        branches.add("model")
    return bool(branches) and _guards_ok(base, trial), frozenset(branches)
def holdout_ok(base: Stats, trial: Stats, branches: frozenset[str]) -> bool:
    if not branches or not _guards_ok(base, trial):
        return False
    auc_ok = base.auc is not None and trial.auc is not None and trial.auc > base.auc
    if "auc" in branches and not auc_ok:
        return False
    return "model" not in branches or trial.model_flags > base.model_flags
def choose(options: list[tuple[int, int, bool]]) -> int | None:
    """Fewest passing entries. A tie takes the lower floor."""
    winners = [option for option in options if option[2]]
    if not winners:
        return None
    winners.sort(key=lambda option: (option[1], option[0]))
    return winners[0][0]
def require_frozen(frozen: dict[str, int | None] | None = None) -> dict[str, int]:
    source = FROZEN if frozen is None else frozen
    out = {}
    for name in ("slop-score", "slop-chop"):
        ratio = source[name]
        if type(ratio) is not int or ratio not in FLOORS:
            raise SystemExit("refusing: no frozen subset")
        out[name] = ratio
    return out
def allowed(corpus: Path) -> Path:
    if corpus.name.startswith(_FORBIDDEN):
        raise SystemExit(f"refusing: {corpus.name}")
    return corpus
def load_phrases(path: Path) -> tuple[set[tuple[str, ...]], int]:
    if path.name not in _PHRASE_FILES:
        raise SystemExit(f"refusing: {path.name}")
    phrases, skipped = set(), 0
    for row in json.loads(path.read_text(encoding="utf-8")):
        parts = tuple(str(row[0]).lower().split())
        if len(parts) in (2, 3) and all(_WORD.fullmatch(part) for part in parts):
            phrases.add(parts)
        else:
            skipped += 1
    return phrases, skipped
def load_pattern_file(path: Path) -> tuple[list, int]:
    if path.name != "flag_patterns.json":
        raise SystemExit(f"refusing: {path.name}")
    return compile_patterns(json.loads(path.read_text(encoding="utf-8")))
def prepare(docs: list, phrases: set[tuple[str, ...]], patterns: list) -> list[Row]:
    rows = []
    for doc in docs:
        report = analyze(doc.text, mode=doc.mode)
        words = tokens(doc.text)
        rows.append(Row(
            doc.label, doc.genre, doc.mode, report.words, word_count(words), report.score,
            list(report.matches), list(report.signals),
            ngram_hits(words, phrases), regex_hits(doc.text, patterns),
            overlap_spans(words, phrases),
        ))
    return rows
def _added(rows: list[Row], attr: str, keep: set[str] | None) -> tuple[dict, dict]:
    hits: dict[str, dict[str, int]] = {"human": {}, "llm": {}}
    words = {"human": 0, "llm": 0}
    for row in rows:
        words[row.label] += row.tokens
        bucket = hits[row.label]
        for key, count in getattr(row, attr).items():
            if keep is not None and key not in keep:
                continue
            bucket[key] = bucket.get(key, 0) + count
    return hits, words
def entry_rates(rows: list[Row], attr: str) -> dict[str, tuple[float, float]]:
    hits, words = _added(rows, attr, None)
    keys = set(hits["human"]) | set(hits["llm"])
    return {key: (rate(hits["human"].get(key, 0), words["human"]),
                  rate(hits["llm"].get(key, 0), words["llm"])) for key in keys}
def apply_scores(rows: list[Row], attr: str, keep: set[str], category: str) -> list[int]:
    scores = []
    for row in rows:
        hits = {key: count for key, count in getattr(row, attr).items() if key in keep}
        scores.append(rescore(row, hits, category))
    return scores
def pool_rates(rows: list[Row], attr: str, keep: set[str]) -> dict[str, list[float]]:
    out = {}
    for genre in ["all", *sorted({row.genre for row in rows})]:
        group = rows if genre == "all" else [row for row in rows if row.genre == genre]
        hits, words = _added(group, attr, keep)
        out[genre] = [rate(sum(hits["human"].values()), words["human"]),
                      rate(sum(hits["llm"].values()), words["llm"])]
    return out
def _dump(stats: Stats) -> dict:
    return {"human_flags": stats.human_flags, "model_flags": stats.model_flags,
            "human_n": stats.human_n, "model_n": stats.model_n,
            "auc": stats.auc, "genre_auc": stats.genre_auc}
def _load(path: Path, split: str) -> list:
    allowed(path)
    return load_docs(path, split)
def _floors(rows: list[Row], attr: str, category: str, rates: dict, base: Stats) -> tuple:
    floors, options, keeps = {}, [], {}
    for floor in FLOORS:
        keep = {key for key, pair in rates.items() if kept(pair[0], pair[1], floor)}
        keeps[floor] = keep
        trial = summarize(rows, apply_scores(rows, attr, keep, category))
        ok, branches = dev_passes(base, trial)
        options.append((floor, len(keep), ok))
        floors[str(floor)] = {"entries": len(keep), "pass": ok, "branches": sorted(branches),
                              "kept": sorted(keep), "dev": _dump(trial),
                              "rates": pool_rates(rows, attr, keep)}
    return floors, options, keeps
def _measure(dev: list[Row], phrases: set, patterns: list) -> dict:
    base = summarize(dev, [row.base for row in dev])
    payload: dict = {"baseline_dev": _dump(base), "candidates": {}, "holdout_read": False,
                     "overlap_spans": sum(row.overlap for row in dev)}
    chosen, keeps = {}, {}
    for name, attr, category in CANDIDATES:
        rates = entry_rates(dev, attr)
        floors, options, keep_map = _floors(dev, attr, category, rates, base)
        chosen[name], keeps[name] = choose(options), keep_map
        catalog = len(phrases) if name == "slop-score" else len(patterns)
        payload["candidates"][name] = {
            "catalog": catalog, "fired": len(rates), "floors": floors, "choice": chosen[name],
            "heavier": sum(human > model for human, model in rates.values()),
            "silent": catalog - len(rates),
        }
    targeted = prepare(
        [doc for doc in _load(TARGETED, "dev") if doc.genre in {"fiction", "academic"}],
        phrases, patterns,
    )
    payload["targeted"] = {}
    for genre in ("fiction", "academic"):
        rows = [row for row in targeted if row.genre == genre]
        block: dict = {"base": _dump(summarize(rows, [row.base for row in rows]))}
        for name, attr, category in CANDIDATES:
            block[name] = {str(floor): _dump(summarize(
                rows, apply_scores(rows, attr, keeps[name][floor], category),
            )) for floor in FLOORS}
        payload["targeted"][genre] = block
    return payload
def measure_holdout(dev: list[Row], hold: list[Row], floors: dict[str, int]) -> dict:
    """Score frozen floors. The keep-set is the dev rates at that floor."""
    base = summarize(hold, [row.base for row in hold])
    payload: dict = {"baseline_holdout": _dump(base), "candidates": {}}
    for name, attr, category in CANDIDATES:
        floor = floors[name]
        rates = entry_rates(dev, attr)
        keep = {key for key, pair in rates.items() if kept(pair[0], pair[1], floor)}
        trial = summarize(hold, apply_scores(hold, attr, keep, category))
        payload["candidates"][name] = {"floor": floor, "entries": len(keep), "holdout": _dump(trial)}
    return payload
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--holdout", action="store_true")
    args = parser.parse_args(argv)
    floors = require_frozen() if args.holdout else None
    bigrams, skip_bi = load_phrases(BIGRAMS)
    trigrams, skip_tri = load_phrases(TRIGRAMS)
    phrases = bigrams | trigrams
    patterns, skipped = load_pattern_file(PATTERNS)
    if floors is not None:
        dev = prepare(_load(CORPUS, "dev"), phrases, patterns)
        hold = prepare(_load(CORPUS, "holdout"), phrases, patterns)
        print(json.dumps(measure_holdout(dev, hold, floors)))
        return
    payload = _measure(prepare(_load(CORPUS, "dev"), phrases, patterns), phrases, patterns)
    payload["patterns_skipped"] = skipped
    payload["patterns_compiled"] = len(patterns)
    payload["phrases_skipped"] = skip_bi + skip_tri
    Path("/tmp/new-marker-kinds.json").write_text(json.dumps(payload), encoding="utf-8")
    print(json.dumps({"skipped": skipped, "phrases_skipped": payload["phrases_skipped"],
                      "holdout_read": payload["holdout_read"],
                      "overlap_spans": payload["overlap_spans"],
                      "choices": {name: item["choice"] for name, item in payload["candidates"].items()}}))
if __name__ == "__main__":
    main()
