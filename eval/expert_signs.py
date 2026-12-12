"""Measure three tells reported by Russell, Karpinska and Iyyer (ACL 2025) on the corpus, before adding any of them.

python eval/expert_signs.py [--include-fiction]

The paper's expert annotators pointed to: the names Emily and Sarah, quotations always in the same format and place,
and titles (Dr., Prof.) used much more than in human text. Each is measured here for the human texts and for each
model; non-fiction only unless `--include-fiction` (the paper used non-fiction articles). A tell is worth a signal only
if the model texts show it clearly more than the human texts do; see docs/corpus-checks.md for what was found.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import load_docs

_NAMES = re.compile(r"\b(?:Emily|Sarah)\b")
_TITLE = re.compile(r"\b(?:Dr|Prof)\.?\s+[A-Z]|\bProfessor\s+[A-Z]")
_QUOTE = re.compile(r"[\"“][^\"“”]{15,}[\"”]")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPH = re.compile(r"\n\s*\n")


def has_common_names(text: str) -> bool:
    return _NAMES.search(text) is not None


def titles_per_1000(text: str) -> float:
    words = len(text.split())
    return len(_TITLE.findall(text)) / words * 1000 if words else 0.0


def paragraphs_ending_in_quote(text: str) -> int:
    """Paragraphs whose last sentence holds a quotation of at least 15 characters."""
    count = 0
    for paragraph in _PARAGRAPH.split(text):
        sentences = _SENTENCE_END.split(paragraph.strip())
        if sentences and _QUOTE.search(sentences[-1]):
            count += 1
    return count


def _line(name: str, texts: list[str]) -> str:
    n = len(texts)
    names = sum(has_common_names(t) for t in texts)
    titled = sum(titles_per_1000(t) > 0 for t in texts)
    repeated = sum(paragraphs_ending_in_quote(t) >= 2 for t in texts)
    rate = sum(titles_per_1000(t) for t in texts) / n
    return (f"| {name} | {n} | {names} ({names / n:.0%}) | {titled} ({titled / n:.0%}) | {rate:.2f} | "
            f"{repeated} ({repeated / n:.0%}) |")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--include-fiction", action="store_true")
    args = ap.parse_args()
    docs = [d for d in load_docs(split="all") if args.include_fiction or d.genre != "fiction"]
    print("| group | texts | Emily or Sarah | a title | titles per 1000 words | 2+ paragraphs ending in a quote |")
    print("|---|---|---|---|---|---|")
    print(_line("human", [d.text for d in docs if d.label == "human"]))
    print(_line("all models", [d.text for d in docs if d.label == "llm"]))
    for model in sorted({d.model for d in docs if d.label == "llm"}):
        print(_line(model, [d.text for d in docs if d.label == "llm" and d.model == model]))


if __name__ == "__main__":
    main()
