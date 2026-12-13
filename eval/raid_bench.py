"""RAID public-benchmark run: sample the train split, score the linters,
report AUC/TPR@5%/flag rates.

The RAID test labels are hidden, so this uses the public TRAIN split (none of
the tools was tuned on it). Streaming only: nothing but the 2000 sampled texts
is stored, under eval/results/raid/ (git-ignored).

    python3 eval/raid_bench.py sample                  # stream train, write manifest + texts
    PYTHONPATH=eval path/to/cmp312/bin/python eval/raid_bench.py score [--limit N]
    PYTHONPATH=eval path/to/cmp312/bin/python eval/raid_bench.py report
    PYTHONPATH=src:eval python3 eval/raid_bench.py binoculars [--n 300]  # needs torch + models

Scoring needs the cmp312 tool venv (slop-guard, defluff, slopvac, clichefix).
The report command only needs the stdlib + pyyaml: it reads scores.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "raid"
SEED = 20261213
MIN_WORDS = 100

DOMAINS = ["abstracts", "books", "news", "poetry", "recipes", "reddit", "reviews", "wiki"]
DOMAIN_ALIASES = {"wikipedia": "wiki"}
CHAT_MODELS = ["chatgpt", "gpt4", "llama-chat", "mistral-chat", "mpt-chat", "cohere-chat"]
HUMAN_PER_DOMAIN = 125


def canonical_domain(raw: str) -> str | None:
    name = (raw or "").strip().lower()
    name = DOMAIN_ALIASES.get(name, name)
    return name if name in DOMAINS else None


def allocation() -> dict:
    """Exact per-cell quotas: 125 humans per domain; machine cells sum to 1000."""
    human = {d: HUMAN_PER_DOMAIN for d in DOMAINS}
    machine = {}
    for i, d in enumerate(DOMAINS):
        per_model = {}
        for j, m in enumerate(CHAT_MODELS):
            per_model[m] = 20 if (i + j) % len(CHAT_MODELS) == 0 else 21
        machine[d] = per_model
    return {"human": human, "machine": machine}


def word_count(text: str) -> int:
    return len(text.split())


def passes_filters(domain: str | None, model: str, nwords: int) -> bool:
    return domain is not None and model in CHAT_MODELS and nwords >= MIN_WORDS


def sample_stream(rows, seed: int = SEED) -> tuple[list[dict], dict]:
    """Stratified reservoir sample over an iterable of raw RAID rows.

    Each row needs id/domain/model/decoding/generation/attack. Returns (selected, stats);
    selected rows gain a human|machine label. Deterministic per seed.
    """
    quotas = allocation()
    rngs = {d: random.Random(f"{seed}:{d}") for d in DOMAINS}
    rngs.update({(d, m): random.Random(f"{seed}:{d}:{m}") for d in DOMAINS for m in CHAT_MODELS})
    human_res: dict[str, list] = {d: [] for d in DOMAINS}
    model_res: dict[tuple, list] = {(d, m): [] for d in DOMAINS for m in CHAT_MODELS}
    counts = {"seen": 0, "short": 0, "skipped_model": 0, "skipped_domain": 0, "skipped_attack": 0}
    unknown_models, unknown_domains, unknown_attacks = set(), set(), set()
    for row in rows:
        counts["seen"] += 1
        attack = str(row.get("attack") or "").strip().lower()
        if attack != "none":
            counts["skipped_attack"] += 1
            unknown_attacks.add(row.get("attack"))
            continue
        domain = canonical_domain(row.get("domain", ""))
        model = str(row.get("model", "")).strip().lower()
        text = str(row.get("generation") or "")
        if domain is None:
            counts["skipped_domain"] += 1
            unknown_domains.add(row.get("domain"))
            continue
        if model != "human" and model not in CHAT_MODELS:
            counts["skipped_model"] += 1
            unknown_models.add(row.get("model"))
            continue
        if word_count(text) < MIN_WORDS:
            counts["short"] += 1
            continue
        label = "human" if model == "human" else "machine"
        if label == "human":
            key, cap = domain, quotas["human"][domain]
            reservoir, rng = human_res[key], rngs[key]
        else:
            key = (domain, model)
            cap = quotas["machine"][domain][model]
            reservoir, rng = model_res[key], rngs[key]
        reservoir.append({"id": row["id"], "domain": domain, "model": row["model"],
                          "decoding": str(row.get("decoding")), "label": label,
                          "n": len(reservoir), "_text": text})
        if len(reservoir) > cap:
            drop = rng.randrange(len(reservoir))
            reservoir.pop(drop)
    selected = [r for d in DOMAINS for r in human_res[d]]
    selected += [r for d in DOMAINS for m in CHAT_MODELS for r in model_res[(d, m)]]
    stats = {**counts, "unknown_models": sorted(map(str, unknown_models)),
             "unknown_domains": sorted(map(str, unknown_domains)),
             "unknown_attacks": sorted(map(str, unknown_attacks)),
             "kept_human": sum(1 for r in selected if r["label"] == "human"),
             "kept_machine": sum(1 for r in selected if r["label"] == "machine")}
    return selected, stats


def write_manifest(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "domain", "model", "decoding", "label"])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in ("id", "domain", "model", "decoding", "label")})


def read_manifest(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def do_sample() -> None:
    from datasets import load_dataset  # local import: only sampling needs it
    quotas = allocation()
    want = sum(quotas["human"].values()) + sum(sum(v.values()) for v in quotas["machine"].values())
    print(f"sampling {want} texts (seed {SEED})", flush=True)
    ds = load_dataset("liamdugan/raid", split="train", streaming=True)
    texts_dir = OUT / "texts"
    if texts_dir.exists():
        for old in texts_dir.glob("*.txt"):
            old.unlink()
    selected, stats = sample_stream(ds, seed=SEED)
    kept_h = [r for r in selected if r["label"] == "human"]
    kept_m = [r for r in selected if r["label"] == "machine"]
    assert len(kept_h) == 1000 and len(kept_m) == 1000, stats["kept"]
    kept_h.sort(key=lambda r: (r["domain"], r["id"]))
    kept_m.sort(key=lambda r: (r["domain"], r["model"], r["id"]))
    rows = kept_h + kept_m
    write_manifest(OUT / "manifest.csv", rows)
    texts_dir.mkdir(parents=True, exist_ok=True)
    for row in rows:
        (texts_dir / f"{row['id']}.txt").write_text(row.pop("_text"), encoding="utf-8")
        del row["n"]
    meta = {"seed": SEED, "min_words": MIN_WORDS, "domains": DOMAINS,
            "chat_models": CHAT_MODELS, "counts": {"kept_human": stats["kept_human"],
            "kept_machine": stats["kept_machine"]},
            "stream_stats": {k: v for k, v in stats.items() if k != "kept"},
            "dataset": "liamdugan/raid", "config": "raid", "split": "train"}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2)[:800])


def checkpoint_path() -> Path:
    return OUT / "scores_partial.jsonl"


def load_checkpoint() -> dict:
    done = {}
    path = checkpoint_path()
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    r = json.loads(line)
                    done[(r["id"], r["tool"])] = (r["score"], r["flag"])
    return done


def save_checkpoint(fh, id_: str, tool: str, score: float, flag: bool) -> None:
    fh.write(json.dumps({"id": id_, "tool": tool, "score": score, "flag": flag}) + "\n")
    fh.flush()


def load_sample() -> tuple[list[dict], list[str]]:
    texts_dir = OUT / "texts"
    rows = read_manifest(OUT / "manifest.csv")
    texts = [(texts_dir / f"{r['id']}.txt").read_text(encoding="utf-8") for r in rows]
    return rows, texts


def score_clichefix(texts: list[str], mode: str, score: str = "hand") -> tuple[list, list]:
    from clichefix import analyze
    from clichefix.logistic import THRESHOLD, logistic_flag

    scores, flags = [], []
    for text in texts:
        if score == "logistic":
            rep = analyze(text, mode=mode, score="logistic")
            value = float(rep.logistic_score)
            scores.append(value)
            flags.append(logistic_flag(value, THRESHOLD))
        else:
            rep = analyze(text, mode=mode)
            scores.append(float(rep.score))
            flags.append(rep.label in ("noticeable", "strong"))
    return scores, flags


def score_trio(texts: list[str]) -> dict[str, tuple[list[float], list[bool]]]:
    import compare_flags

    out: dict[str, tuple[list[float], list[bool]]] = {}
    for name in ("slop-guard", "defluff", "slopvac"):
        scores, flags = [], []
        started = time.perf_counter()
        for text in texts:
            score, flagged, _ = compare_flags._one(name, text)
            scores.append(float(score))
            flags.append(bool(flagged))
        out[name] = (scores, flags)
        print(f"{name}: {time.perf_counter() - started:.1f}s", flush=True)
    return out


def do_score(limit: int = 0) -> None:
    import time

    rows, texts = load_sample()
    if limit:
        rows, texts = rows[:limit], texts[:limit]
    print(f"scoring {len(texts)} texts", flush=True)
    done = load_checkpoint()
    fh = checkpoint_path().open("a", encoding="utf-8")
    out: dict = {"order": [r["id"] for r in rows], "tools": {}}
    combos = [("clichefix-auto", "auto", "hand"), ("clichefix-general", "general", "hand"), ("clichefix-logistic", "auto", "logistic")]
    for key, mode, kind in combos:
        scores, flags, n_new = [], [], 0
        started = time.perf_counter()
        for i, (row, text) in enumerate(zip(rows, texts)):
            hit = done.get((row["id"], key))
            if hit is None:
                s, f = score_clichefix([text], mode, kind)
                hit = (s[0], f[0])
                save_checkpoint(fh, row["id"], key, hit[0], hit[1])
                n_new += 1
            scores.append(hit[0])
            flags.append(hit[1])
            if (i + 1) % 500 == 0:
                print(f"  {key}: {i + 1}/{len(texts)} scored, {n_new} new", flush=True)
        out["tools"][key] = {"scores": scores, "flags": flags,
                             "seconds": round(time.perf_counter() - started, 1)}
    trio_names = ["slop-guard", "defluff", "slopvac"]
    trio_scores: dict = {name: [] for name in trio_names}
    trio_flags: dict = {name: [] for name in trio_names}
    import compare_flags
    n_new = 0
    started = time.perf_counter()
    for i, (row, text) in enumerate(zip(rows, texts)):
        for name in trio_names:
            hit = done.get((row["id"], name))
            if hit is None:
                score, flagged, _ = compare_flags._one(name, text)
                hit = (float(score), bool(flagged))
                save_checkpoint(fh, row["id"], name, hit[0], hit[1])
                n_new += 1
            trio_scores[name].append(hit[0])
            trio_flags[name].append(hit[1])
        if (i + 1) % 200 == 0:
            print(f"  slop trio: {i + 1}/{len(texts)} scored, {n_new} new", flush=True)
    for name in trio_names:
        out["tools"][name] = {"scores": trio_scores[name], "flags": trio_flags[name],
                              "seconds": None}
    print(f"slop trio: {round(time.perf_counter() - started, 1)}s this run", flush=True)
    fh.close()
    (OUT / "scores.json").write_text(json.dumps(out), encoding="utf-8")
    print("wrote scores.json:", {k: len(v["scores"]) for k, v in out["tools"].items()})


def summarize(human: list[float], model: list[float], flags_h: list[bool],
              flags_m: list[bool]) -> dict:
    from evallib import auc, caught_at

    return {"auc": auc(model, human), "tpr_at_5fpr": caught_at(human, model, 0.05),
            "human_flags": sum(flags_h), "n_human": len(flags_h),
            "model_flags": sum(flags_m), "n_model": len(flags_m)}


def do_report() -> None:
    from evallib import auc, caught_at

    rows = read_manifest(OUT / "manifest.csv")
    scores = json.loads((OUT / "scores.json").read_text(encoding="utf-8"))
    domains = sorted({r["domain"] for r in rows})
    header = "| tool | AUC | AUC by domain | TPR@5%FPR | human flagged | model flagged |"
    print("# RAID scores (train slice, 1000 human + 1000 model)")
    print(header)
    print("|" + " --- |" * 6)
    for tool, payload in scores["tools"].items():
        by_domain = []
        for domain in domains:
            idx = [i for i, r in enumerate(rows) if r["domain"] == domain]
            mh = [payload["scores"][i] for i in idx if rows[i]["label"] == "human"]
            mm = [payload["scores"][i] for i in idx if rows[i]["label"] == "machine"]
            by_domain.append(f"{domain} {auc(mm, mh):.3f}")
        mh_all = [s for r, s in zip(rows, payload["scores"]) if r["label"] == "human"]
        mm_all = [s for r, s in zip(rows, payload["scores"]) if r["label"] == "machine"]
        fh = [f for r, f in zip(rows, payload["flags"]) if r["label"] == "human"]
        fm = [f for r, f in zip(rows, payload["flags"]) if r["label"] == "machine"]
        tpr = f"{caught_at(mh_all, mm_all, 0.05):.2%}"
        print(f"| {tool} | {auc(mm_all, mh_all):.3f} | {' ; '.join(by_domain)} |"
              f" {tpr} | {sum(fh)}/{len(fh)} | {sum(fm)}/{len(fm)} |")


def do_binoculars(n: int = 300, seed: int = 1) -> None:
    import random

    from clichefix.detectors import predictability

    rows, texts = load_sample()
    order = list(range(len(rows)))
    random.Random(seed).shuffle(order)
    picked = sorted(order[:n])
    out = []
    for i in picked:
        try:
            value = predictability.score(texts[i])
        except Exception as exc:  # noqa: BLE001 - record and continue; timing run, not eval
            value = None
            print(f"skip {rows[i]['id']}: {type(exc).__name__}", flush=True)
        out.append({"id": rows[i]["id"], "label": rows[i]["label"], "score": value})
    (OUT / "binoculars.json").write_text(json.dumps(out), encoding="utf-8")
    print(f"wrote {len(out)} binoculars scores")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["sample", "score", "report", "binoculars"])
    ap.add_argument("--limit", type=int, default=0, help="score/report: only first N rows")
    ap.add_argument("--n", type=int, default=300, help="binoculars: how many texts")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    if args.cmd == "sample":
        do_sample()
    elif args.cmd == "score":
        do_score(args.limit)
    elif args.cmd == "report":
        do_report()
    elif args.cmd == "binoculars":
        do_binoculars(args.n, args.seed)


if __name__ == "__main__":
    main()
