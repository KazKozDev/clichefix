"""Measure simple signs of a text with "no thoughts of its own": how concrete or generic it is.

python eval/originality_probe.py [--by-genre] [--by-model]

Russell et al. (ACL 2025): expert readers named originality as one of four groups of clues. A rule-based tool cannot
judge ideas, so this looks for what generic text lacks or overuses: numbers, names, dates and units; vague words and
hedges; the first person; sentences that only restate an earlier one. Each feature is a rate per 100 words (the last is
a share of sentences). The table gives the AUC for model texts as the positive class on `dev` and on `holdout`
(0.5 = no difference; below 0.5 the model texts have *less* of it). Choose on dev, confirm on holdout.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import auc, load_docs, mean

_TOKEN = re.compile(r"[A-Za-z0-9']+")
_NUMBER = re.compile(r"\b\d[\d.,]*\b")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_DETAIL = re.compile(
    r"\b(?:1[5-9]|20)\d{2}\b"
    r"|\b(?:January|February|March|April|June|July|August|September|October|November|December)\b|\bMay\s+\d"
    r"|\d[\d.,]*\s?(?:%|percent\b)"
    r"|[$€£]\s?\d"
    r"|\b\d[\d.,]*\s?(?:km|kg|mb|gb|ms|hours?|minutes?|days?|weeks?|months?|years?|miles?|dollars|euros)\b")
VAGUE = frozenset(["various", "numerous", "several", "factors", "factor", "aspects", "aspect", "elements", "element", "areas", "area", "significant", "significantly", "important", "key", "overall", "generally", "many", "different", "certain", "things", "thing", "ways", "way", "variety", "range", "number", "wide", "diverse", "multiple"])
HEDGES = frozenset(["may", "might", "could", "often", "typically", "generally", "usually", "sometimes", "perhaps", "possibly", "likely", "tend", "tends", "somewhat", "relatively", "arguably"])
FIRST_PERSON = frozenset(["i", "my", "me", "mine", "myself", "we", "our", "us", "ours"])
STOP = frozenset(["that", "this", "with", "have", "from", "were", "been", "they", "their", "there", "which", "when", "what", "would", "could", "should", "about", "into", "than", "then", "them", "also", "more", "most", "some", "such", "only", "over", "very", "just"])
MIN_CONTENT = 4
RESTATE = 0.5


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


def _rate(count: int, text: str) -> float:
    n = len(_tokens(text))
    return 100 * count / n if n else 0.0


def number_rate(text: str) -> float:
    return _rate(len(_NUMBER.findall(text)), text)


def name_rate(text: str) -> float:
    """Capitalised words inside a sentence (not its first word, not "I")."""
    count = 0
    for sentence in _SENTENCE_END.split(text):
        count += sum(1 for w in sentence.split()[1:] if re.match(r"[A-Z][a-z]{2,}", w) and w != "I")
    return _rate(count, text)


def detail_rate(text: str) -> float:
    """Years, month names, percentages, money and quantities with a unit."""
    return _rate(len(_DETAIL.findall(text)), text)


def vague_rate(text: str) -> float:
    return _rate(sum(t.lower() in VAGUE for t in _tokens(text)), text)


def hedge_rate(text: str) -> float:
    return _rate(sum(t.lower() in HEDGES for t in _tokens(text)), text)


def first_person_rate(text: str) -> float:
    return _rate(sum(t.lower() in FIRST_PERSON for t in _tokens(text)), text)


def _content(sentence: str) -> frozenset[str]:
    return frozenset(t.lower() for t in _tokens(sentence) if len(t) >= MIN_CONTENT and t.lower() not in STOP)


def restating_share(text: str) -> float:
    """Share of the sentences with enough content words that repeat the content of an earlier sentence."""
    seen: list[frozenset[str]] = []
    judged = restating = 0
    for sentence in _SENTENCE_END.split(text):
        content = _content(sentence)
        if len(content) < MIN_CONTENT:
            continue
        judged += 1
        if any(len(content & before) / len(content | before) >= RESTATE for before in seen):
            restating += 1
        seen.append(content)
    return restating / judged if judged else 0.0


FEATURES: dict[str, Callable[[str], float]] = {
    "numbers": number_rate, "names": name_rate, "dates, %, money, units": detail_rate,
    "vague words": vague_rate, "hedges": hedge_rate, "first person": first_person_rate,
    "restating sentences": restating_share,
}


def _auc(docs: list, feature: Callable[[str], float]) -> float | None:
    human = [feature(d.text) for d in docs if d.label == "human"]
    model = [feature(d.text) for d in docs if d.label == "llm"]
    return auc(model, human)


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--by-genre", action="store_true", help="AUC per genre (all texts)")
    ap.add_argument("--by-model", action="store_true", help="AUC per model against all human texts (all texts)")
    args = ap.parse_args()

    dev, holdout, everything = (load_docs(split=s) for s in ("dev", "holdout", "all"))
    print("| feature | AUC dev | AUC held-back | mean, human | mean, model |")
    print("|---|---|---|---|---|")
    for name, feature in FEATURES.items():
        human = mean([feature(d.text) for d in everything if d.label == "human"])
        model = mean([feature(d.text) for d in everything if d.label == "llm"])
        print(f"| {name} | {_fmt(_auc(dev, feature))} | {_fmt(_auc(holdout, feature))} | {_fmt(human)} | {_fmt(model)} |")
    if args.by_genre:
        genres = sorted({d.genre for d in everything})
        print("\n| feature | " + " | ".join(genres) + " |\n|---|" + "---|" * len(genres))
        for name, feature in FEATURES.items():
            cells = [_fmt(_auc([d for d in everything if d.genre == g], feature)) for g in genres]
            print(f"| {name} | " + " | ".join(cells) + " |")
    if args.by_model:
        models = sorted({d.model for d in everything if d.label == "llm"})
        humans = [d for d in everything if d.label == "human"]
        print("\n| feature | " + " | ".join(models) + " |\n|---|" + "---|" * len(models))
        for name, feature in FEATURES.items():
            cells = [_fmt(_auc(humans + [d for d in everything if d.model == m], feature)) for m in models]
            print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
