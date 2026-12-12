"""Shared helpers for the evaluation scripts: corpus metadata, scoring, metrics."""

from __future__ import annotations

import csv
import hashlib
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "corpus"
PROMPTS = ROOT / "prompts"
CHATGPT_RELEASE = "2022-11-30"
META_FIELDS = ["file", "label", "genre", "model", "version", "date", "prompt_id", "variant",
               "source", "license", "split", "writer"]
GENRE_MODE = {"business": "business", "academic": "general", "fiction": "fiction",
              "social": "social", "docs": "docs"}
THRESHOLDS = (15, 40, 70)  # clean / light, light / noticeable, noticeable / strong (scoring.label_for)


def load_prompts(path: Path | None = None) -> list[dict]:
    return yaml.safe_load((path or PROMPTS / "prompts.yaml").read_text(encoding="utf-8"))


def load_variants(path: Path | None = None) -> list[dict]:
    return yaml.safe_load((path or PROMPTS / "variants.yaml").read_text(encoding="utf-8"))


def assign_split(key: str, dev_share: int = 70) -> str:
    """Deterministic split. `key` is the prompt id (model texts) or file name (human texts)."""
    return "dev" if int(hashlib.sha1(key.encode()).hexdigest(), 16) % 100 < dev_share else "holdout"


@dataclass
class Doc:
    file: str
    label: str  # human | llm
    genre: str
    model: str = ""
    version: str = ""
    date: str = ""
    prompt_id: str = ""
    variant: str = ""
    source: str = ""
    license: str = ""
    split: str = "dev"
    writer: str = ""  # human texts: native | learner | translated; model texts: empty
    text: str = field(default="", repr=False)

    @property
    def mode(self) -> str:
        return GENRE_MODE.get(self.genre, "general")


def load_docs(corpus: Path = CORPUS, split: str = "all", genre: str | None = None) -> list[Doc]:
    meta = corpus / "meta.csv"
    if not meta.exists():
        raise SystemExit(f"{meta} not found: run build_meta.py first")
    docs = []
    with meta.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            d = Doc(**{k: row.get(k, "") or "" for k in META_FIELDS})
            if d.label not in ("human", "llm"):
                raise SystemExit(f"{d.file}: label must be human or llm, got {d.label!r}")
            if (split != "all" and d.split != split) or (genre and d.genre != genre):
                continue
            d.text = (corpus / d.file).read_text(encoding="utf-8")
            docs.append(d)
    return docs


# ---------------------------------------------------------------- metrics
def auc(pos: list[float], neg: list[float]) -> float | None:
    """P(score of a random llm text > score of a random human text); ties count half."""
    if not pos or not neg:
        return None
    ranked = sorted([(s, 1) for s in pos] + [(s, 0) for s in neg])
    rank_sum, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        avg_rank = (i + j + 1) / 2  # ranks are 1-based
        rank_sum += avg_rank * sum(lab for _, lab in ranked[i:j])
        i = j
    return (rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def ranks(values: list[float]) -> list[float]:
    """1-based ranks, smallest value first; equal values share their average rank."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        for k in range(i, j):
            out[order[k]] = (i + j + 1) / 2
        i = j
    return out


def rank_sum(*score_lists: list[float]) -> list[float]:
    """Combine detectors without fitted weights: add each text's rank in every list (higher = more model-like)."""
    if len({len(s) for s in score_lists}) > 1:
        raise ValueError("score lists must have the same length")
    return [sum(r) for r in zip(*(ranks(s) for s in score_lists), strict=True)]


def fpr_cut(human: list[float], fpr: float) -> float:
    """The score that lets at most `fpr` of the human texts through: a text is flagged only if it scores
    strictly above it (the false-positive rule of RAID, Dugan et al. 2024). Ties with the cut are not flagged."""
    ranked = sorted(human, reverse=True)
    k = max(int(len(ranked) * fpr), 0)
    return ranked[k] if k < len(ranked) else -1.0  # the (k+1)-th highest human score


def caught_at(human: list[float], llm: list[float], fpr: float) -> float:
    """Share of `llm` scores strictly above the cut that lets `fpr` of the human scores through."""
    cut = fpr_cut(human, fpr)
    return sum(s > cut for s in llm) / len(llm)


def rate_at(scores: list[float], threshold: float) -> float | None:
    return sum(s >= threshold for s in scores) / len(scores) if scores else None


def bootstrap_ci(human: list[float], llm: list[float], threshold: float, n: int = 1000,
                 seed: int = 0) -> tuple[tuple[float, float] | None, tuple[float, float] | None]:
    """95% intervals for the false-positive rate (human) and true-positive rate (llm)."""
    rng = random.Random(seed)

    def interval(values):
        if not values:
            return None
        rates = sorted(rate_at(rng.choices(values, k=len(values)), threshold) for _ in range(n))
        return rates[int(0.025 * n)], rates[int(0.975 * n) - 1]

    return interval(human), interval(llm)


def fisher_one_sided(a: int, b: int, c: int, d: int) -> float:
    """P(X >= a) for a 2x2 table [[a, b], [c, d]] (a = hits among llm, c = hits among human).

    Hypergeometric tail; exact and dependency-free.
    """
    n1, n2, k = a + b, c + d, a + c
    total = math.comb(n1 + n2, k)
    return sum(math.comb(n1, x) * math.comb(n2, k - x)
               for x in range(a, min(n1, k) + 1)) / total


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def fmt(value: float | None, digits: int = 2, pct: bool = False) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.0f}%" if pct else f"{value:.{digits}f}"


# ---------------------------------------------------------------- running clichefix
def analyze_docs(docs: list[Doc], detectors: bool = True, era: str | None = None,
                 grammar: bool | str = False, mode: str | None = None) -> list:
    """Run clichefix on every document in the mode of its genre. Returns reports in order.

    era: one era for all texts (the era of the models in the corpus); None = no era adjustment.
    grammar: spaCy grammar analysis (slower).
    mode: one mode for every text, or "auto"; None = the mode of each text's genre.
    """
    from clichefix import analyze

    return [analyze(d.text, mode=mode or d.mode, detectors=detectors, era=era, grammar=grammar)
            for d in docs]


def split_scores(docs: list[Doc], scores: list[float]) -> tuple[list[float], list[float]]:
    human = [s for d, s in zip(docs, scores, strict=True) if d.label == "human"]
    llm = [s for d, s in zip(docs, scores, strict=True) if d.label == "llm"]
    return human, llm
