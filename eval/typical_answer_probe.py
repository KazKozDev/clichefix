"""Is a text closer to what a model would write on the same task than a human text is? (TODO 11.6b, originality)

python eval/typical_answer_probe.py generate --out DIR --model qwen3:4b-instruct-2507-q4_K_M \\
    --base-url http://localhost:11434/v1 [--per-cell 40] [--refs 2] [--seed 1]
python eval/typical_answer_probe.py score DIR [--embedder intfloat/multilingual-e5-small]

The corpus has no human text written for the same task as a model text, so the "typical answer" is made fresh for
every text, human or model, the same way: `generate` asks a local model to write the task that could have produced
the text (kind of text and topic only, no details), then to answer that task `--refs` times. `score` embeds the text
and its answers and prints the AUC (model texts as the positive class) of three numbers: the mean similarity to the
answers, the best match, and the "task gain" (mean similarity minus the similarity to the answers made for other
texts of the same genre, which removes what is common to the genre). Choose on dev, confirm on holdout.
`generate` is resumable: a file already in DIR/refs.csv is skipped. A sample with the same number of texts from each
label and split is used because the local model is slow.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from evallib import Doc, auc, load_docs, mean

DEFAULT_EMBEDDER = "intfloat/multilingual-e5-small"
TASK_PROMPT = ("Read the text below. Write the one-sentence request that someone could have given a writer to get a "
               "text like it. Name only the kind of text and its topic; do not include any names, numbers or other "
               "details from the text. Return only the request.\n\n{text}")
REFERENCE_PROMPT = "{task}\n\nWrite about {words} words. Return only the text."
MIN_WORDS, MAX_WORDS = 80, 300  # the answer is about as long as the text, within these limits
MAX_TOKENS = 512


def cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def similarity_to_references(vec: list[float], refs: list[list[float]]) -> tuple[float, float]:
    """(mean, best) cosine similarity of `vec` to the reference vectors."""
    if not refs:
        raise ValueError("no reference answers")
    sims = [cosine(vec, r) for r in refs]
    return sum(sims) / len(sims), max(sims)


def pick_sample(docs: list[Doc], per_cell: int, seed: int) -> list[Doc]:
    """Up to `per_cell` texts from each (split, label) cell, seeded."""
    rng = random.Random(seed)
    cells: dict[tuple[str, str], list[Doc]] = {}
    for d in sorted(docs, key=lambda d: d.file):
        cells.setdefault((d.split, d.label), []).append(d)
    picked: list[Doc] = []
    for key in sorted(cells):
        group = cells[key]
        rng.shuffle(group)
        picked += group[:per_cell]
    return picked


def derive_task(text: str, ask: Callable[[str], str]) -> str:
    task = ask(TASK_PROMPT.format(text=text)).strip().strip('"“”').strip()
    if not task:
        raise ValueError("the model returned an empty task")
    return task


def reference_answers(task: str, copies: int, ask: Callable[[str], str], words: int = 150) -> list[str]:
    return [ask(REFERENCE_PROMPT.format(task=task, words=words)).strip() for _ in range(copies)]


def _asker(args: argparse.Namespace, words: int) -> Callable[[str], str]:
    from clichefix import rewrite

    return lambda prompt: rewrite._ask(prompt, None, args.model, words, rewrite._post, args.base_url)


def generate(args: argparse.Namespace) -> None:
    from clichefix import rewrite

    corpus = [d for d in load_docs(split="all") if d.label == "human" or d.variant == "plain"]  # raw model output only
    docs = pick_sample(corpus, args.per_cell, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "refs.csv"
    done = {row["file"] for row in csv.DictReader(path.open(encoding="utf-8"))} if path.exists() else set()
    fields = ["file", "label", "genre", "split", "task"] + [f"ref{i}" for i in range(1, args.refs + 1)]
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        if not done:
            writer.writeheader()
        for i, d in enumerate(docs, 1):
            if d.file in done:
                continue
            words = min(MAX_WORDS, max(MIN_WORDS, len(d.text.split())))
            try:
                task = derive_task(d.text, _asker(args, 60))
                refs = reference_answers(task, args.refs, _asker(args, words), words)
            except (ValueError, rewrite.RewriteError) as exc:
                print(f"{i}/{len(docs)} {d.file}: skipped, {exc}", file=sys.stderr, flush=True)
                continue
            writer.writerow({"file": d.file, "label": d.label, "genre": d.genre, "split": d.split, "task": task,
                             **{f"ref{n}": r for n, r in enumerate(refs, 1)}})
            fh.flush()
            print(f"{i}/{len(docs)} {d.file}", file=sys.stderr, flush=True)


def embed(texts: list[str], name: str) -> list[list[float]]:
    """Unit-length mean-pooled vectors of an E5-style model from the local cache (nothing is downloaded)."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    local_only = not Path(name).is_dir()
    tok = AutoTokenizer.from_pretrained(name, local_files_only=local_only)
    model = AutoModel.from_pretrained(name, local_files_only=local_only).eval()
    out: list[list[float]] = []
    with torch.no_grad():
        for i in range(0, len(texts), 16):
            enc = tok(["query: " + t for t in texts[i:i + 16]], padding=True, truncation=True, max_length=MAX_TOKENS,
                      return_tensors="pt")
            hidden = model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1)
            out += torch.nn.functional.normalize(pooled, dim=-1).tolist()
    return out


def _fmt(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def _auc(rows: list[dict], key: str) -> float | None:
    return auc([r[key] for r in rows if r["label"] == "llm"], [r[key] for r in rows if r["label"] == "human"])


def score(args: argparse.Namespace) -> None:
    by_file = {d.file: d for d in load_docs(split="all")}
    refs_rows = [r for r in csv.DictReader((args.dir / "refs.csv").open(encoding="utf-8")) if r["file"] in by_file]
    n_refs = len([k for k in refs_rows[0] if k.startswith("ref")])
    texts = [by_file[r["file"]].text for r in refs_rows]
    refs = [r[f"ref{i}"] for r in refs_rows for i in range(1, n_refs + 1)]
    vecs = embed(texts + refs, args.embedder)
    text_vecs, ref_vecs = vecs[:len(texts)], vecs[len(texts):]
    own = [ref_vecs[i * n_refs:(i + 1) * n_refs] for i in range(len(refs_rows))]

    rows: list[dict] = []
    for i, r in enumerate(refs_rows):
        mean_sim, best = similarity_to_references(text_vecs[i], own[i])
        others = [v for j, other in enumerate(refs_rows) if j != i and other["genre"] == r["genre"] for v in own[j]]
        baseline = similarity_to_references(text_vecs[i], others)[0] if others else 0.0
        rows.append({"label": r["label"], "genre": r["genre"], "split": r["split"], "mean": mean_sim, "best": best,
                     "gain": mean_sim - baseline})

    print(f"{len(rows)} texts: {sum(r['label'] == 'human' for r in rows)} human, "
          f"{sum(r['label'] == 'llm' for r in rows)} model; {n_refs} answers each\n")
    print("| number | AUC dev | AUC held-back | mean, human | mean, model |\n|---|---|---|---|---|")
    for key, name in (("mean", "similarity to the answers"), ("best", "best match"), ("gain", "task gain")):
        dev = [r for r in rows if r["split"] == "dev"]
        hold = [r for r in rows if r["split"] == "holdout"]
        h = mean([r[key] for r in rows if r["label"] == "human"])
        m = mean([r[key] for r in rows if r["label"] == "llm"])
        print(f"| {name} | {_fmt(_auc(dev, key))} | {_fmt(_auc(hold, key))} | {_fmt(h)} | {_fmt(m)} |")
    genres = sorted({r["genre"] for r in rows})
    print("\n| number | " + " | ".join(genres) + " |\n|---|" + "---|" * len(genres))
    for key, name in (("mean", "similarity to the answers"), ("gain", "task gain")):
        cells = [_fmt(_auc([r for r in rows if r["genre"] == g], key)) for g in genres]
        print(f"| {name} | " + " | ".join(cells) + " |")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="ask a local model for the task and the typical answers")
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--model", required=True)
    g.add_argument("--base-url", required=True)
    g.add_argument("--per-cell", type=int, default=40, help="texts per (split, label) cell")
    g.add_argument("--refs", type=int, default=2, help="typical answers per text")
    g.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("score", help="embed and print the AUC tables")
    s.add_argument("dir", type=Path)
    s.add_argument("--embedder", default=DEFAULT_EMBEDDER)
    args = ap.parse_args()
    generate(args) if args.cmd == "generate" else score(args)


if __name__ == "__main__":
    main()
