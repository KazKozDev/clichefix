"""Build a modern human fiction set from Reddit WritingPrompts (Fan et al. 2018).

Reads ONLY the train split of the downloaded tarball in
eval/results/cache_targeted/writingprompts/ (never test/valid, to stay clean for
future model-vs-human work). Picks 120 prompt/story pairs with a fixed seed:
stories 350-550 words, English prose, no meta talk, no explicit sexual content,
no poems, one story per prompt. Cleans Reddit markup (<newline> tokens to real
line breaks, removes stray markdown). Splits by prompt into fiction_dev (80)
and fiction_holdout (40) written to eval/corpus_wp_dev/human/ and
eval/corpus_wp_holdout/human/ as wp-NNN.txt with a human_sources.csv each
(same format as eval/corpus/human_sources.csv, CRLF).

Also writes the prompt sheet to eval/results/wp-prompts.csv by default
(file_name,split,model,prompt) for the SAME prompts rewritten as an instruction, for 5 models but
only 30 dev prompts + 16 holdout prompts per model (= 230 rows).

Usage: python eval/build_wp_set.py [--prompts PATH]
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE = HERE / "results" / "cache_targeted" / "writingprompts"
TRAIN_SRC = CACHE / "writingprompts" / "train.wp_source"
TRAIN_TGT = CACHE / "writingprompts" / "train.wp_target"
DEV_DIR = HERE / "corpus_wp_dev" / "human"
HOLDOUT_DIR = HERE / "corpus_wp_holdout" / "human"
PROMPT_SHEET = HERE / "results" / "wp-prompts.csv"

SEED = 20261213
WANT = 120
DEV_N = 80
LO, HI = 350, 550
MODELS = ["gpt", "claude", "grok", "gemini", "deepseek"]
DEV_SHEET_N = 30
HOLDOUT_SHEET_N = 16

META_RE = re.compile(
    r"(?i)\b(?:Edit\s*:|Thanks for reading|Thanks for the (?:gold|upvote)|comment below)"
    r"|\[(?:removed|deleted)\]|\bupvote(?:d)?\b"
)
EXPLICIT_RE = re.compile(
    r"(?i)\b(porn|erotic|explicit sex|graphic sex|masturbat|orgasm|cumshot|blowjob|"
    r"incest|bestiality|rape|molest)\b"
)
MARKDOWN_RE = re.compile(r"(\*\*|__|\*|~~|`>" + r"|`)")

_DETOK = None


def _detok():
    global _DETOK
    if _DETOK is None:
        from sacremoses import MosesDetokenizer

        _DETOK = MosesDetokenizer(lang="en")
    return _DETOK


def detokenize(text: str) -> str:
    """Join Moses-tokenized text: spacing, PTB quotes, contractions, ellipsis."""
    # PTB double quotes: pair them in order -> open/close, then straight quotes
    parts = re.split(r"(``|'')", text)
    quote_open = True
    buf = []
    for part in parts:
        if part == "``" or part == "''":
            buf.append(" OPENQ " if quote_open else " CLOSEQ ")
            quote_open = not quote_open
        else:
            buf.append(part)
    text = "".join(buf)
    out = _detok().detokenize(text.split(), return_str=True)
    out = out.replace("OPENQ", '"').replace("CLOSEQ", '"')
    # strip spaces inside quotes: " word " -> "word"
    out = re.sub(r'"\s+([^"]*?)\s+"', r'"\1"', out)
    # contractions Moses leaves split
    for suf in ("n't", "'s", "'re", "'ve", "'ll", "'d", "'m"):
        out = re.sub(r"(\w) " + re.escape(suf) + r"\b", r"\1" + suf, out)
    # hyphens: word - word (spaced hyphen) -> word-word; amb- ition -> ambition
    out = re.sub(r"(\w) - (\w)", r"\1-\2", out)
    out = re.sub(r"(\w)- (\w)", r"\1\2", out)
    # decimal numbers (Moses may attach the dot to the left digit)
    out = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", out)
    # ellipsis stays; lone double-dot end marker -> single period
    out = re.sub(r"\. \. \.(?=\s|$)", "...", out)
    out = re.sub(r"(?<!\.)\.\.(?!\.)", ".", out)
    return out


def strip_prompt_prefix(prompt: str) -> str:
    """Remove the leading [WP]/[ WP ] tag from a WritingPrompts prompt."""
    return re.sub(r"^\s*\[\s*WP\s*\]\s*", "", prompt).strip()


def clean_text(raw: str) -> str:
    """Turn WP markup into plain prose: <newline> -> line break, detokenize, strip markdown."""
    text = strip_prompt_prefix(raw)
    parts = [detokenize(chunk) for chunk in text.replace("<newline>", "\n").split("\n")]
    text = "\n".join(parts)
    text = MARKDOWN_RE.sub("", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def word_count(text: str) -> int:
    return len(text.split())


def is_poem(text: str) -> bool:
    """Heuristic: many short lines with similar length suggests verse."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 8:
        return False
    short = sum(1 for line in lines if len(line.split()) <= 12)
    return short / len(lines) > 0.7 and len(lines) > 12


def is_valid_story(text: str, n_words: int) -> bool:
    if not (LO <= n_words <= HI):
        return False
    if META_RE.search(text):
        return False
    if EXPLICIT_RE.search(text):
        return False
    return not is_poem(text)


def pick_pairs() -> list:
    prompts = TRAIN_SRC.read_text(encoding="utf-8").splitlines()
    stories = TRAIN_TGT.read_text(encoding="utf-8").splitlines()
    assert len(prompts) == len(stories), (len(prompts), len(stories))
    rng = random.Random(SEED)
    order = list(range(len(prompts)))
    rng.shuffle(order)
    seen_prompts: set = set()
    picked = []
    for i in order:
        prompt = strip_prompt_prefix(prompts[i])
        if not prompt or prompt in seen_prompts:
            continue
        story = clean_text(stories[i])
        if not is_valid_story(story, word_count(story)):
            continue
        seen_prompts.add(prompt)
        picked.append((prompt, story))
        if len(picked) >= WANT:
            break
    return picked


def write_split(items: list, start: int, outdir: Path) -> list:
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, (prompt, story) in enumerate(items, start=start):
        name = f"wp-{k:03d}.txt"
        story = clean_text(story)
        (outdir / name).write_text(story + "\n", encoding="utf-8")
        wc = word_count(story)
        rows.append(
            {
                "file": f"human/{name}",
                "date": "pre-2017",
                "source": (
                    "WritingPrompts, Fan et al. 2018 "
                    "(Reddit pre-2017); prompt: "
                    + (prompt[:120] + ("..." if len(prompt) > 120 else ""))
                ),
                "license": "Reddit content, research use",
                "notes": f"train split, seed {SEED}; {wc} words",
                "writer": "native",
            }
        )
    csv_path = outdir.parent / "human_sources.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["file", "date", "source", "license", "notes", "writer"])
        w.writeheader()
        w.writerows(rows)
    return rows


def write_prompt_sheet(dev_items: list, holdout_items: list, path: Path | str | None = None) -> int:
    rng = random.Random(SEED + 1)
    dev_idx = sorted(rng.sample(range(len(dev_items)), DEV_SHEET_N))
    hold_idx = sorted(rng.sample(range(len(holdout_items)), HOLDOUT_SHEET_N))
    rows = []
    for model in MODELS:
        for j in dev_idx:
            prompt = clean_text(dev_items[j][0]).strip().removesuffix(".")
            end = "" if prompt.endswith((".", "!", "?", '"')) else "."
            rows.append(
                {
                    "file_name": f"{model}__wp-{j + 1:03d}__plain.txt",
                    "split": "dev",
                    "model": model,
                    "prompt": (
                        f"Write a short story for this prompt: {prompt}{end} Write about 450 words."
                    ),
                }
            )
        for j in hold_idx:
            prompt = clean_text(holdout_items[j][0]).strip().removesuffix(".")
            end = "" if prompt.endswith((".", "!", "?", '"')) else "."
            rows.append(
                {
                    "file_name": f"{model}__wp-{81 + j:03d}__plain.txt",
                    "split": "holdout",
                    "model": model,
                    "prompt": (
                        f"Write a short story for this prompt: {prompt}{end} Write about 450 words."
                    ),
                }
            )
    out = Path(path) if path is not None else PROMPT_SHEET
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["file_name", "split", "model", "prompt"])
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--prompts", default=None,
                    help="where to write the prompt sheet (default: eval/results/wp-prompts.csv)")
    args = ap.parse_args(argv)
    picked = pick_pairs()
    print(f"picked {len(picked)} pairs")
    if len(picked) < WANT:
        sys.exit(f"only {len(picked)} valid pairs, need {WANT}")
    dev_items, holdout_items = picked[:DEV_N], picked[DEV_N:]
    dev_rows = write_split(dev_items, 1, DEV_DIR)
    hold_rows = write_split(holdout_items, DEV_N + 1, HOLDOUT_DIR)
    n_sheet = write_prompt_sheet(dev_items, holdout_items, args.prompts)
    print(f"dev {len(dev_rows)}, holdout {len(hold_rows)}, sheet {n_sheet}")
    for stale in (DEV_DIR / "human_sources.csv", HOLDOUT_DIR / "human_sources.csv"):
        if stale.exists():
            stale.unlink()


if __name__ == "__main__":
    main()
