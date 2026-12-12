"""How much does the score move when a text is disguised with simple character-level attacks?

    python eval/attacks.py [--split dev|holdout|all] [--threshold 40] [--seed 1]

Attacks follow the RAID list (Dugan et al., ACL 2024) that need no model: homoglyphs, zero-width
spaces, extra spaces, case swaps, deleted articles, British spelling, misspellings, shuffled digits.
Like RAID, the subtle ones touch only a small share of the text. The two model-based attacks
(paraphrase, synonym swap) are not here: see TODO 1.2.

For every attack the table gives the mean score of model texts and of human texts, the share of
model texts at or above the threshold (true positives) and of human texts (false positives).
A good result is a model-text column that stays near the "none" row.
"""

from __future__ import annotations

import argparse
import random
import re
from collections.abc import Callable
from dataclasses import replace

from evallib import THRESHOLDS, analyze_docs, fmt, load_docs, mean, rate_at, split_scores

SHARE = 0.2  # share of words or letters a subtle attack touches
CYRILLIC_LOOKALIKES = {"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у"}
BRITISH = (("ize", "ise"), ("yze", "yse"), ("color", "colour"), ("center", "centre"), ("behavior", "behaviour"))

Attack = Callable[[str, random.Random], str]


def _words(text: str) -> list[str]:
    return re.split(r"(\s+)", text)  # keeps the separators so the text can be joined back


def _map_words(text: str, rng: random.Random, share: float, fn: Callable[[str], str]) -> str:
    return "".join(w if w.isspace() or rng.random() > share else fn(w) for w in _words(text))


def homoglyph_some(text: str, rng: random.Random) -> str:
    return "".join(CYRILLIC_LOOKALIKES[c] if c in CYRILLIC_LOOKALIKES and rng.random() < SHARE else c
                   for c in text)


def homoglyph_every_e(text: str, rng: random.Random) -> str:
    return text.replace("e", CYRILLIC_LOOKALIKES["e"])


def zero_width(text: str, rng: random.Random) -> str:
    return _map_words(text, rng, SHARE, lambda w: w[:len(w) // 2] + "\u200b" + w[len(w) // 2:])


def extra_spaces(text: str, rng: random.Random) -> str:
    return re.sub(r" ", lambda m: "  " if rng.random() < SHARE else " ", text)


def swap_case(text: str, rng: random.Random) -> str:
    return _map_words(text, rng, SHARE / 2, str.swapcase)


def delete_articles(text: str, rng: random.Random) -> str:
    return re.sub(r"\b(?:the|a|an) ", "", text, flags=re.IGNORECASE)


def british_spelling(text: str, rng: random.Random) -> str:
    for us, uk in BRITISH:
        text = text.replace(us, uk)
    return text


def misspell(text: str, rng: random.Random) -> str:
    def swap(word: str) -> str:
        if len(word) < 4 or not word.isalpha():
            return word
        i = rng.randrange(1, len(word) - 2)
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]

    return _map_words(text, rng, SHARE / 2, swap)


def shuffle_digits(text: str, rng: random.Random) -> str:
    def shuffle(m: re.Match[str]) -> str:
        digits = list(m.group(0))
        rng.shuffle(digits)
        return "".join(digits)

    return re.sub(r"\d{2,}", shuffle, text)


ATTACKS: dict[str, Attack] = {
    "none": lambda text, rng: text,
    "homoglyph, 1 in 5 look-alike letters": homoglyph_some,
    "homoglyph, every e": homoglyph_every_e,
    "zero-width space in 1 in 5 words": zero_width,
    "extra spaces after 1 in 5 spaces": extra_spaces,
    "case swapped in 1 in 10 words": swap_case,
    "articles deleted": delete_articles,
    "British spelling": british_spelling,
    "misspelling in 1 in 10 words": misspell,
    "digits shuffled": shuffle_digits,
}


def run(split: str, threshold: float, seed: int) -> list[dict]:
    docs = load_docs(split=split)
    rows = []
    for name, attack in ATTACKS.items():
        rng = random.Random(seed)  # the same dice for every attack, so rows are comparable
        attacked = [replace(d, text=attack(d.text, rng)) for d in docs]
        scores = [r.score for r in analyze_docs(attacked)]
        human, llm = split_scores(attacked, scores)
        rows.append({"attack": name, "llm_mean": mean(llm), "human_mean": mean(human),
                     "tpr": rate_at(llm, threshold), "fpr": rate_at(human, threshold)})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=("dev", "holdout", "all"), default="all")
    parser.add_argument("--threshold", type=float, default=THRESHOLDS[1])
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    rows = run(args.split, args.threshold, args.seed)
    base = rows[0]["llm_mean"]
    print(f"| attack | model texts, mean score | change | human texts, mean score | "
          f"model texts at {args.threshold:g}+ | human texts at {args.threshold:g}+ |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['attack']} | {fmt(r['llm_mean'], 1)} | {r['llm_mean'] - base:+.1f} | {fmt(r['human_mean'], 1)} | "
              f"{fmt(r['tpr'], pct=True)} | {fmt(r['fpr'], pct=True)} |")


if __name__ == "__main__":
    main()
