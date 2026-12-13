"""Fiction marker candidates from wp_dev, grouped by prompt. Report only; nothing is frozen."""

from __future__ import annotations

import argparse
import csv
import random
import re
from collections import Counter
from pathlib import Path

from evallib import CORPUS, auc, load_docs

from clichefix import analyze
from clichefix.models import Match
from clichefix.modes import apply_mode
from clichefix.scoring import label_for, score_matches

SEED = 7
MODEL_MIN_DF, HUMAN_MAX_DF = 0.08, 0.03
WEIGHT = 2
PROMPTS_CSV = Path(__file__).resolve().parent / "results" / "wp-prompts.csv"
SLOP11 = [("could", "hear"), ("face", "pale"), ("figure", "emerged"),
          ("fingers", "flying", "across"), ("first", "time"), ("held", "breath"),
          ("leaned", "forward"), ("looked", "like"), ("raised", "eyebrow"),
          ("would", "never"), ("young", "woman")]
SENSE = [("the", "air", "was", "thick", "with"), ("a", "smile", "tugged", "at")]
_WORD = re.compile(r"[A-Za-z']+")
_SENT = re.compile(r"[^.!?…]+[.!?…]", re.DOTALL)
_DIALOGUE_VERBS = ("said", "asked", "replied", "whispered", "shouted", "murmured")
_NAME = re.compile(r"[A-Z][a-z']{1,}$")

def tokenize(text: str) -> list[str]:
    return [tok if _WORD.fullmatch(tok) else "\x00"
            for m in re.finditer(r"[A-Za-z']+|[0-9]+", text.lower()) for tok in [m.group()]]

def ngrams(words: list, n: int) -> list[tuple[str, ...]]:
    return [tuple(words[i:i + n]) for i in range(len(words) - n + 1)
            if all(w != "\x00" for w in words[i:i + n])]

def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.findall(text.replace("\u2019", "'")) if s.strip()]

def openers(text: str) -> list[tuple[str, ...]]:
    return [tuple(w[:2]) for s in sentences(text)
            if len(w := [x for x in tokenize(s) if x != "\x00"]) >= 2]

def closer_trigram(text: str) -> tuple[str, ...] | None:
    words = [w for w in tokenize(text) if w != "\x00"]
    return tuple(words[-3:]) if len(words) >= 3 else None

def closer_opener(text: str) -> tuple[str, ...] | None:
    sents = sentences(text)
    if not sents:
        return None
    words = [w for w in tokenize(sents[-1]) if w != "\x00"]
    return tuple(words[:2]) if len(words) >= 2 else None

def features(text: str) -> dict[str, int]:
    toks = [w for w in tokenize(text) if w != "\x00"]
    out: dict[str, int] = Counter()
    for w in toks:
        out[f"w:{w}"] += 1
    full = tokenize(text)
    for n, prefix in ((2, "g2"), (3, "g3")):
        for gram in ngrams(full, n):
            out[f"{prefix}:{' '.join(gram)}"] += 1
    for gram in openers(text):
        out[f"open:{' '.join(gram)}"] += 1
    tail, head = closer_trigram(text), closer_opener(text)
    if tail:
        out[f"close:{' '.join(tail)}"] += 1
    if head:
        out[f"closeopen:{' '.join(head)}"] += 1
    out["p:emdash"] = text.count("\u2014") + text.count("--")
    out["p:semicolon"] = text.count(";")
    out["p:ellipsis"] = len(re.findall(r"\.\.\.|…", text))
    out["p:exclaim"] = text.count("!")
    out["p:question"] = text.count("?")
    out["d:quoted"] = text.count('"') // 2 + text.count("\u201c")
    low = text.lower()
    for verb in _DIALOGUE_VERBS:
        out[f"d:{verb}"] += len(re.findall(rf"\b{verb}\b", low))
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    out["para:count"] = len(paras)
    out["para:short"] = sum(1 for p in paras if len(p.split()) <= 15)
    names = 0
    for sent in sentences(text):
        for tok in re.findall(r"[A-Za-z']+", sent)[1:]:
            if _NAME.fullmatch(tok):
                names += 1
    out["n:names"] = names
    joined = " ".join(toks)
    for phrase in SENSE:
        out["s:" + " ".join(phrase)] = joined.count(" ".join(phrase))
    return dict(out)

def rate(hits: int, words: int) -> float:
    return hits * 1000 / words if words else 0.0

def keep(human_df: float, model_df: float, human_rate: float, model_rate: float) -> bool:
    return model_df >= MODEL_MIN_DF and human_df <= HUMAN_MAX_DF and model_rate > human_rate

def prompt_key(doc) -> str:
    if getattr(doc, "prompt_id", ""):
        return doc.prompt_id
    m = re.search(r"wp-\d+", doc.file or "")
    return m.group(0) if m else doc.file

def grouped_folds(rows: list, seed: int = SEED, k: int = 5) -> list[list]:
    groups: dict[str, list] = {}
    for i, d in enumerate(rows):
        groups.setdefault(prompt_key(d), []).append(i)
    order = sorted(groups)
    random.Random(seed).shuffle(order)
    out: list = [[] for _ in range(k)]
    for n, key in enumerate(order):
        out[n % k].extend(groups[key])
    return out

def prompt_contains(tokens: list, phrase: tuple) -> bool:
    if len(phrase) == 1:
        return phrase[0] in tokens
    return any(tuple(tokens[i:i + len(phrase)]) == phrase for i in range(len(tokens) - len(phrase) + 1))

def echo_fraction(model_hits: int, model_echo_hits: int) -> float:
    return model_echo_hits / max(model_hits, 1)

def echo_drop(model_hits: int, model_echo_hits: int) -> bool:
    return model_hits > 0 and model_echo_hits / model_hits > 0.5

def key_tokens(key: str) -> tuple | None:
    kind, _, rest = key.partition(":")
    return tuple(rest.split()) if kind in ("w", "g2", "g3", "s", "open", "close", "closeopen") else None

def select_top_k(ranked: list, k: int) -> list:
    return [r["key"] for r in sorted(ranked, key=lambda r: -r["gap"])[:k]]

def choose_combo(cands: list, wp_cap: int, main_cap: int):
    ok = [c for c in cands if c["oof_auc"] is not None and c["main_h"] <= main_cap
          and c["wp_h"] <= wp_cap]
    if not ok:
        return None
    ok.sort(key=lambda c: (-c["oof_auc"], c["k"], c["w"]))
    return (ok[0]["k"], ok[0]["w"])

def rescore(matches: list, words: int, signals: list, mode: str, hits: dict, weight: int = WEIGHT) -> int:
    extras = [Match(f"cand:{i}", "fiction", "fiction", i, i + 1, key, weight, "", None)
              for i, (key, count) in enumerate(sorted(hits.items())) for _ in range(count)]
    scaled = apply_mode(extras, mode)
    score, _, _ = score_matches([*matches, *scaled], words, signals)
    return score

def is_flagged(score: int, mode: str) -> bool:
    return label_for(score, mode) in ("noticeable", "strong")

def summarize(docs: list, scores: list) -> dict:
    human = [s for d, s in zip(docs, scores, strict=True) if d.label == "human"]
    model = [s for d, s in zip(docs, scores, strict=True) if d.label == "llm"]
    modes_h = [d.mode for d in docs if d.label == "human"]
    modes_m = [d.mode for d in docs if d.label == "llm"]
    return {"n_human": len(human), "n_llm": len(model),
            "flagged_human": sum(is_flagged(s, m) for s, m in zip(human, modes_h, strict=True)),
            "flagged_llm": sum(is_flagged(s, m) for s, m in zip(model, modes_m, strict=True)),
            "auc": auc(model, human)}

def candidates(rows: list, feats: list) -> list[dict]:
    n = {"human": sum(1 for d in rows if d.label == "human"),
         "llm": sum(1 for d in rows if d.label == "llm")}
    words = {"human": 0, "llm": 0}
    hits: dict[str, Counter] = {"human": Counter(), "llm": Counter()}
    present: dict[str, Counter] = {"human": Counter(), "llm": Counter()}
    for doc, feat in zip(rows, feats, strict=True):
        words[doc.label] += feat["_words"]
        for key, count in feat.items():
            if key == "_words":
                continue
            hits[doc.label][key] += count
            present[doc.label][key] += 1
    out = []
    for key in set(hits["human"]) | set(hits["llm"]):
        h_df = present["human"].get(key, 0) / max(n["human"], 1)
        m_df = present["llm"].get(key, 0) / max(n["llm"], 1)
        h_rate = rate(hits["human"].get(key, 0), words["human"])
        m_rate = rate(hits["llm"].get(key, 0), words["llm"])
        if keep(h_df, m_df, h_rate, m_rate):
            out.append({"key": key, "human_df": h_df, "model_df": m_df,
                        "human_rate": h_rate, "model_rate": m_rate,
                        "gap": m_rate - h_rate})
    return sorted(out, key=lambda r: -r["gap"])

def slop_retest(rows: list, feats: list) -> list[dict]:
    out = []
    for gram in SLOP11:
        key = f"g{len(gram)}:{' '.join(gram)}"
        hh = sum(1 for d, f in zip(rows, feats, strict=True) if d.label == "human" and key in f)
        mh = sum(1 for d, f in zip(rows, feats, strict=True) if d.label == "llm" and key in f)
        hw = sum(f["_words"] for d, f in zip(rows, feats, strict=True) if d.label == "human")
        mw = sum(f["_words"] for d, f in zip(rows, feats, strict=True) if d.label == "llm")
        nh = sum(1 for d in rows if d.label == "human")
        nm = sum(1 for d in rows if d.label == "llm")
        out.append({"key": key, "human_df": hh / max(nh, 1), "model_df": mh / max(nm, 1),
                    "human_rate": rate(hh, hw), "model_rate": rate(mh, mw)})
    return out

def featurize(docs: list) -> list[dict]:
    out = []
    for doc in docs:
        feat = features(doc.text)
        feat["_words"] = sum(1 for t in tokenize(doc.text) if t != "\x00")
        out.append(feat)
    return out

def prompt_tokens(text: str) -> list:
    return [w for w in tokenize(text.lower()) if w != "\x00"]

def count_echo(rows: list, feats: list, keys: set, prompts: Path | str | None = None) -> dict:
    """Per key: model hits total vs hits in texts whose own prompt contains the key."""
    model_prompts: dict[str, dict] = {}
    with open(Path(prompts) if prompts is not None else PROMPTS_CSV, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            model_prompts.setdefault(row["model"], {})[row["file_name"].split("__")[1]] = row["prompt"]
    out: dict[str, list] = {}
    for doc, feat in zip(rows, feats, strict=True):
        if doc.label == "human":
            continue
        ptoks = prompt_tokens(model_prompts.get(doc.model, {}).get(doc.prompt_id, ""))
        for key in keys:
            toks = key_tokens(key)
            if toks is None or key not in feat:
                continue
            entry = out.setdefault(key, [0, 0])
            entry[0] += feat[key]
            if prompt_contains(ptoks, toks):
                entry[1] += feat[key]
    return out


def cv_pass(rows: list, feats: list, pool: set, seed: int = SEED) -> tuple:
    """Grouped 5-fold pass: pooled OOF stats per key, stability, per-fold top-20 hits."""
    pooled: dict[str, list] = {}
    stable: dict[str, int] = Counter()
    tops = []
    for fold in grouped_folds(rows, seed):
        held = set(fold)
        tr = [i for i in range(len(rows)) if i not in held]
        gaps = {r["key"]: r["gap"] for r in candidates([rows[i] for i in tr], [feats[i] for i in tr])
                if r["key"] in pool}
        for key in gaps:
            stable[key] += 1
        top = sorted(gaps, key=lambda k: gaps[k], reverse=True)[:20]
        per = []
        for i in fold:
            for key in pool:
                if key in feats[i]:
                    b = pooled.setdefault(key, [0, 0, 0, 0, 0, 0])
                    j = 0 if rows[i].label == "human" else 3
                    b[j] += feats[i]["_words"]
                    b[j + 1] += 1
                    b[j + 2] += feats[i][key]
            per.append((i, {key: feats[i][key] for key in top if key in feats[i]}))
        tops.append(per)
    gaps = {k: rate(v[5], v[3]) - rate(v[2], v[0]) for k, v in pooled.items()}
    return pooled, stable, gaps, tops

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--limit", type=int, default=0, help="debug: use only the first N docs")
    ap.add_argument("--prompts", default=None,
                    help="model prompts CSV (default: eval/results/wp-prompts.csv)")
    args = ap.parse_args(argv)
    corpus = Path(__file__).resolve().parent / "corpus_wp_dev"
    docs = load_docs(corpus, "dev")
    if args.limit:
        docs = docs[: args.limit]
    reports = [analyze(d.text, mode=d.mode) for d in docs]
    feats = featurize(docs)
    base = summarize(docs, [r.score for r in reports])
    auc_shown = f"{base['auc']:.4f}" if base["auc"] is not None else "n/a"
    print(f"baseline: human {base['flagged_human']}/{base['n_human']} "
          f"model {base['flagged_llm']}/{base['n_llm']} auc {auc_shown}")
    kept = candidates(docs, feats)
    print(f"keepers: {len(kept)}")
    for row in kept[:25]:
        print(f"  {row['key'][:44]:46} h {row['human_df']:.0%} m {row['model_df']:.0f} "
              f"gap {row['gap']:.2f}")
    print("slop11:")
    for row in slop_retest(docs, feats):
        print(f"  {row['key'][:36]:38} h {row['human_df']:.0%} m {row['model_df']:.0f}")
    keys = {r["key"] for r in kept}
    echo = count_echo(docs, feats, keys, args.prompts)
    dropped = sorted(k for k, (t, e) in echo.items() if echo_drop(t, e))
    print(f"echo-dropped: {len(dropped)}: " + ",".join(dropped))
    for row in kept[:25]:
        t, e = echo.get(row["key"], (0, 0))
        mark = "DROP" if row["key"] in dropped else "keep"
        print(f"  {row['key'][:36]:38} echo {e}/{t} frac {echo_fraction(t, e):.2f} {mark}")
    pool = keys - set(dropped)
    print(f"pool: {len(pool)}")
    pooled, stable, gaps, tops = cv_pass(docs, feats, pool)
    print(f"stable: {sum(1 for v in stable.values() if v >= 3)}/{len(pool)} in >=3/5 folds")
    ranked = sorted(pool, key=lambda k: -gaps[k])
    print("pooled OOF top 20:")
    for key in ranked[:20]:
        v = pooled[key]
        print(f"  {key[:40]:42} h {v[2]}hit/{v[1]}df m {v[5]}hit/{v[4]}df gap {gaps[key]:.2f}")
    shared = {d.prompt_id for d in docs if d.label == "llm"} & \
        {prompt_key(d) for d in docs if d.label == "human"}
    print(f"prompts: {len(shared)} shared model/human ids; folds keep each prompt in one fold")
    main_docs = load_docs(CORPUS, "dev")
    main_reports = [analyze(d.text, mode=d.mode) for d in main_docs]
    main_feats = featurize(main_docs)
    main_base = summarize(main_docs, [r.score for r in main_reports])
    fic_idx = [i for i, d in enumerate(main_docs) if d.genre == "fiction"]
    fic_base = summarize([main_docs[i] for i in fic_idx], [main_reports[i].score for i in fic_idx])
    mb_auc = f"{main_base['auc']:.4f}" if main_base["auc"] is not None else "n/a"
    fb_auc = f"{fic_base['auc']:.4f}" if fic_base["auc"] is not None else "n/a"
    print(f"main dev base: human {main_base['flagged_human']}/{main_base['n_human']} "
          f"model {main_base['flagged_llm']}/{main_base['n_llm']} auc {mb_auc}")
    print(f"main fiction base: human {fic_base['flagged_human']}/{fic_base['n_human']} "
          f"model {fic_base['flagged_llm']}/{fic_base['n_llm']} auc {fb_auc}")
    grid = []
    for k in (5, 10, 15, 20):
        if k > len(ranked):
            continue
        keep = set(ranked[:k])
        for w in (1, 2):
            oof = []
            for per in tops:
                for i, hits in per:
                    use = {key: c for key, c in hits.items() if key in keep}
                    if use:
                        s = rescore(reports[i].matches, reports[i].words, reports[i].signals,
                                    docs[i].mode, use, w)
                    else:
                        s = reports[i].score
                    oof.append((docs[i].label, docs[i].mode, s))
            human = [s for lb, m, s in oof if lb == "human"]
            model = [s for lb, m, s in oof if lb == "llm"]
            wp_h = sum(is_flagged(s, m) for lb, m, s in oof if lb == "human")
            a = auc([float(s) for s in model], [float(s) for s in human])
            main_h = 0
            for doc, rep, feat in zip(main_docs, main_reports, main_feats, strict=True):
                use = {key: feat[key] for key in keep if key in feat}
                if use:
                    s = rescore(rep.matches, rep.words, rep.signals, doc.mode, use, w)
                else:
                    s = rep.score
                main_h += doc.label == "human" and is_flagged(s, doc.mode)
            grid.append({"k": k, "w": w, "oof_auc": a, "wp_h": wp_h, "main_h": main_h})
            shown = round(a, 4) if a is not None else None
            print(f"  K={k} w={w} oof_auc={shown} wp_h={wp_h} main_h={main_h}")
    choice = choose_combo(grid, base["flagged_human"] + 2, main_base["flagged_human"])
    print(f"caps: wp_h<={base['flagged_human'] + 2} main_h<={main_base['flagged_human']} choice={choice}")
    frozen = select_top_k([{"key": k, "gap": gaps[k]} for k in ranked],
                            choice[0]) if choice else []
    weight = choice[1] if choice else WEIGHT
    keep = set(frozen)

    def apply_all(target_docs, target_reports, target_feats):
        out = []
        for doc, rep, feat in zip(target_docs, target_reports, target_feats, strict=True):
            use = {key: feat[key] for key in keep if key in feat}
            if use:
                out.append(rescore(rep.matches, rep.words, rep.signals, doc.mode, use, weight))
            else:
                out.append(rep.score)
        return out

    ws = apply_all(docs, reports, feats)
    ms = apply_all(main_docs, main_reports, main_feats)
    for name, dd, ss in (("wp", docs, ws), ("main-fiction", [main_docs[i] for i in fic_idx],
                                            [ms[i] for i in fic_idx]), ("main", main_docs, ms)):
        b = summarize(dd, ss)
        auc_s = f"{b['auc']:.4f}" if b["auc"] is not None else "n/a"
        print(f"{name}: human {b['flagged_human']}/{b['n_human']} "
              f"model {b['flagged_llm']}/{b['n_llm']} auc {auc_s}")
    print(f"frozen ({len(frozen)} @w{weight}): " + ",".join(frozen))
    extra = sorted((set(dropped) | set(frozen)) - {r["key"] for r in kept[:25]})
    for key in extra:
        t, e = echo.get(key, (0, 0))
        mark = "DROP" if key in dropped else "keep"
        print(f"  {key[:36]:38} echo {e}/{t} frac {echo_fraction(t, e):.2f} {mark}")


if __name__ == "__main__":
    main()
