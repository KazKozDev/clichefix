"""Look for words and phrases that model texts use in more documents than human texts do.

Exploratory, on the dev split by default. Topic words are filtered by requiring a phrase to occur
in texts for several different prompts; the human side has other topics, so read the list as
candidates, not findings. Confirm any candidate on the holdout split before it goes to the dictionary.

    python eval/find_markers.py [--split dev] [--model gpt] [--genre fiction] [--n 1 2 3] [--min-prompts 4]
                                [--top 25] [--csv eval/results/candidate_markers.csv]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evallib

WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
FENCE = re.compile(r"```.*?```", re.DOTALL)
STYLE = {  # characters or line starts counted per 1000 words, to see formatting differences
    "em dash —": "—", "en dash –": "–", "curly double “": "“", "curly apostrophe ’": "’",
    "straight double \"": '"', "semicolon ;": ";", "colon :": ":", "exclamation !": "!",
    "ellipsis …": "…", "bold **": "**", "backtick `": "`",
}


def tokens(text: str) -> list[str]:
    text = FENCE.sub(" ", text).lower().replace("’", "'").replace("‘", "'")
    return WORD.findall(text)


def ngram_set(words: list[str], sizes) -> set[str]:
    return {" ".join(words[i:i + n]) for n in sizes for i in range(len(words) - n + 1)}


def style_table(docs) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    groups = defaultdict(list)
    for d in docs:
        groups["human" if d.label == "human" else d.model].append(d.text)
    for g, texts in sorted(groups.items()):
        words = sum(len(t.split()) for t in texts) or 1
        row = {name: 1000 * sum(t.count(ch) for t in texts) / words for name, ch in STYLE.items()}
        row["numbered or bullet lines"] = 1000 * sum(
            len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s", t, re.MULTILINE)) for t in texts) / words
        out[g] = row
    return out


def find(docs, sizes=(1, 2, 3), min_prompts=4, min_docs=4, max_p=0.01):
    human = [d for d in docs if d.label == "human"]
    model = [d for d in docs if d.label != "human"]
    h_df: Counter = Counter()
    m_df: Counter = Counter()
    m_prompts: dict[str, set] = defaultdict(set)
    m_models: dict[str, set] = defaultdict(set)
    for d in human:
        h_df.update(ngram_set(tokens(d.text), sizes))
    for d in model:
        for g in ngram_set(tokens(d.text), sizes):
            m_df[g] += 1
            m_prompts[g].add(d.prompt_id)
            m_models[g].add(d.model)
    rows = []
    nh, nm = len(human), len(model)
    for g, a in m_df.items():
        if a < min_docs or len(m_prompts[g]) < min_prompts:
            continue
        c = h_df.get(g, 0)
        lift = (a / nm) / ((c + 0.5) / (nh + 1))
        if lift < 2:
            continue
        p = evallib.fisher_one_sided(a, nm - a, c, nh - c)
        if p <= max_p:
            rows.append({"phrase": g, "n": g.count(" ") + 1, "model_docs": a, "human_docs": c,
                         "lift": round(lift, 1), "p": p, "prompts": len(m_prompts[g]),
                         "models": ",".join(sorted(m_models[g]))})
    rows.sort(key=lambda r: (r["p"], -r["lift"]))
    return rows, nh, nm


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, default=evallib.CORPUS)
    ap.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    ap.add_argument("--genre", help="only this genre (business, academic, fiction, social, docs)")
    ap.add_argument("--model", help="only this model's texts (default: all models)")
    ap.add_argument("--variant", default="plain", help="variant of the model texts; 'all' for every one")
    ap.add_argument("--n", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--min-prompts", type=int, default=4)
    ap.add_argument("--min-docs", type=int, default=4)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args(argv)
    docs = evallib.load_docs(args.corpus, args.split, args.genre)
    docs = [d for d in docs if d.label == "human" or (
        (not args.model or d.model == args.model) and (args.variant == "all" or d.variant == args.variant))]
    rows, nh, nm = find(docs, tuple(args.n), args.min_prompts, args.min_docs)
    print(f"{nh} human and {nm} model texts ({args.split}); {len(rows)} candidates with p <= 0.01, "
          f"lift >= 2, in >= {args.min_prompts} prompts")
    print("With this many candidates, expect some false ones: confirm on holdout before using any.\n")
    for n in args.n:
        part = [r for r in rows if r["n"] == n][:args.top]
        print(f"--- {n}-word candidates")
        for r in part:
            print(f"  {r['phrase']:<32} model {r['model_docs']:>3}/{nm}  human {r['human_docs']:>3}/{nh}  "
                  f"lift {r['lift']:>5}  p={r['p']:.1e}  {r['models']}")
    print("\n--- style per 1000 words (all texts in this selection)")
    table = style_table(docs)
    cols = list(next(iter(table.values())))
    print("  " + " " * 8 + "".join(f"{c[:14]:>16}" for c in cols))
    for g, row in table.items():
        print(f"  {g:<8}" + "".join(f"{row[c]:>16.1f}" for c in cols))
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["phrase"])
            w.writeheader()
            w.writerows(rows)
        print(f"\nwrote {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
