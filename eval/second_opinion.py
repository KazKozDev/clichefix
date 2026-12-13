"""Main DEV only. Run with the repo venv once Binoculars is cached.

Rule, fixed before the numbers: a method is worth a later confirmation batch only
if its out-of-fold AUC beats the hand score by at least 0.02 and a cut chosen on
the training folds flags at most 7 of 119 humans on the held-out fold. Cuts, in
order: proportional budget, the 94th percentile of training human scores, the
94th percentile of inner out-of-fold human scores, then above every training human.

To fill an empty cache, run with torch/transformers and the two local default
Qwen snapshots available. With a separate Python environment use PYTHONPATH=src.
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict

import numpy as np
from evallib import ROOT, analyze_docs, auc, load_docs

from clichefix.detectors import predictability as bino
from clichefix.dictionary import load_markers
from clichefix.scoring import FICTION_NOTICEABLE_AT, NOTICEABLE_AT

CACHE = ROOT / "results/cache_targeted/second_opinion"


def fold_ids(docs):
    """Keep each prompt or exact human source together. Balance genre and label."""
    groups = defaultdict(list)
    for i, d in enumerate(docs):
        group = d.prompt_id if d.label == "llm" else d.source or d.file
        groups[d.label, group].append(i)
    strata, labels = Counter(), Counter()
    folds = np.full(len(docs), -1)
    for key, idx in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        label, _ = key
        genre = docs[idx[0]].genre
        fold = min(range(5), key=lambda f: (strata[label, genre, f], labels[label, f], f))
        strata[label, genre, fold] += len(idx)
        labels[label, fold] += len(idx)
        folds[idx] = fold
    return folds


def features(report, dictionary_ids):
    values = {"category/" + k: v for k, v in report.category_scores.items()}
    values.update((k, v) for k, v in report.contributions.items() if k not in dictionary_ids)
    return values


def fit(x, y):
    """Standardize on training rows. Newton fit, sum log loss + ||w||²/2."""
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1
    z = np.column_stack((np.ones(len(y)), (x - center) / scale))
    beta = np.zeros(z.shape[1])
    penalty = np.eye(len(beta))
    penalty[0, 0] = 0

    def objective(b):
        t = z @ b
        return np.sum(np.logaddexp(0, t) - y * t) + .5 * (b[1:] @ b[1:])

    for _ in range(100):
        p = np.exp(-np.logaddexp(0, -(z @ beta)))
        grad = z.T @ (p - y) + penalty @ beta
        if np.max(np.abs(grad)) < 1e-8:
            break
        hessian = (z.T * (p * (1 - p))) @ z + penalty
        step = np.linalg.solve(hessian, grad)
        if np.max(np.abs(step)) < 1e-10:
            break
        old = objective(beta)
        for _ in range(40):
            if objective(beta - step) <= old + 1e-12:
                break
            step *= .5
        beta -= step
    else:
        raise ArithmeticError("Logistic fit did not converge")
    weights = beta[1:] / scale
    return float(beta[0] - center @ weights), weights


def budget_cut(human, budget):
    """Strictly above this boundary flags at most budget human examples, including ties."""
    return float(np.sort(human)[::-1][budget])


def human_percentile(human, pct=94):
    """A score must sit strictly above this percentile of the human scores."""
    return float(np.percentile(np.asarray(human, dtype=float), pct))


def weight_stability(fold_weights):
    """Sign agreement across folds, and max/min of the absolute weight. A zero column has ratio 1."""
    weights = np.vstack(fold_weights)
    signs = np.sign(weights)
    same = np.all(signs == signs[:1], axis=0)
    lo = np.min(np.abs(weights), axis=0)
    hi = np.max(np.abs(weights), axis=0)
    ratio = np.divide(hi, lo, out=np.ones_like(hi), where=lo > 0)
    ratio[(lo == 0) & (hi > 0)] = np.inf
    return same, ratio


def first_within_budget(rows, budget=7):
    """First (name, human flags, model flags) whose human count is known and within budget."""
    for name, human, model in rows:
        if human is not None and human <= budget:
            return name, human, model
    return None


def identical_pairs(names, matrix):
    pairs = []
    for i, name in enumerate(names):
        for j in range(i + 1, len(names)):
            if np.array_equal(matrix[:, i], matrix[:, j]):
                pairs.append(f"{name} = {names[j]}")
    return pairs


def nested_percentile_cut(x, y, folds, test_fold, pct=94):
    """94th percentile of human scores from models that did not train on that human.

    The held-out fold is scored by a model that also left it out, so the cut is on that scale.
    """
    train = folds != test_fold
    honest = np.full(len(y), np.nan)
    for inner in range(5):
        if inner == test_fold:
            continue
        seen = train & (folds != inner)
        held = train & (folds == inner)
        intercept, weights = fit(x[seen], y[seen])
        honest[held] = intercept + x[held] @ weights
    return human_percentile(honest[train & (y == 0)], pct)


def cached_numbers(docs, cache):
    cache.mkdir(parents=True, exist_ok=True)
    values = []
    for doc in docs:
        path = cache / (doc.file.split("/")[-1].removesuffix(".txt") + ".json")
        key = {"file": doc.file, "sha256": hashlib.sha256(doc.text.encode()).hexdigest(),
               "observer": bino.DEFAULT_OBSERVER, "performer": bino.DEFAULT_PERFORMER}
        row = json.loads(path.read_text()) if path.exists() else {}
        if any(row.get(k) != v for k, v in key.items()):
            # Explicitly measure short DEV texts too, as requested for this experiment.
            value = bino.score(doc.text)
            if value is None or not np.isfinite(value):
                raise ValueError(f"No finite Binoculars measurement for {doc.file}")
            row = dict(**key, binoculars=value, source="raw text")
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(row))
            tmp.replace(path)
        values.append(row["binoculars"])
    result = np.array(values)
    if not np.all(np.isfinite(result)):
        raise ValueError("Non-finite cached Binoculars measurement")
    return result


def _counts(mask, y):
    return int(mask[y == 0].sum()), int(mask[y == 1].sum())


def evaluate(x, y, folds, learned):
    """One held-out prediction per row, plus train-only operating points."""
    oof = np.empty(len(y))
    budget_flags = np.empty(len(y), dtype=bool)
    p94_flags = np.empty(len(y), dtype=bool)
    max_flags = np.empty(len(y), dtype=bool)
    nested_flags = np.empty(len(y), dtype=bool) if learned else None
    fold_w = []
    for fold in range(5):
        test = folds == fold
        train = ~test
        if learned:
            intercept, weights = fit(x[train], y[train])
            scores = intercept + x @ weights
            fold_w.append(weights)
            nest = nested_percentile_cut(x, y, folds, fold)
        else:
            scores = x[:, 0]
            nest = None
        train_h = scores[train & (y == 0)]
        oof[test] = scores[test]
        budget_flags[test] = scores[test] > budget_cut(train_h, len(train_h) * 7 // 119)
        p94_flags[test] = scores[test] > human_percentile(train_h)
        max_flags[test] = scores[test] > float(np.max(train_h))
        if nest is not None:
            nested_flags[test] = scores[test] > nest
    cut = budget_cut(oof[y == 0], 7)
    pooled_h, pooled_m = _counts(oof > cut, y)
    train_h, train_m = _counts(budget_flags, y)
    p94_h, p94_m = _counts(p94_flags, y)
    max_h, max_m = _counts(max_flags, y)
    nest_h = nest_m = None
    if nested_flags is not None:
        nest_h, nest_m = _counts(nested_flags, y)
    stats = {"auc": auc(oof[y == 1].tolist(), oof[y == 0].tolist()), "cut": cut,
             "human": pooled_h, "model": pooled_m, "train_cut_h": train_h, "train_cut_m": train_m,
             "p94_h": p94_h, "p94_m": p94_m, "max_h": max_h, "max_m": max_m,
             "nested94_h": nest_h, "nested94_m": nest_m}
    if fold_w:
        same, ratio = weight_stability(fold_w)
        finite = ratio[np.isfinite(ratio)]
        stats["sign_stable"] = int(same.sum())
        stats["n_weights"] = len(same)
        stats["median_abs_ratio"] = float(np.median(finite)) if len(finite) else None
    return stats, fold_w


def print_stability(names, weights, fold_w):
    folds = np.vstack(fold_w)
    same, ratio = weight_stability(folds)
    print(f"sign-stable {int(same.sum())}/{len(names)}")
    for i in np.argsort(-np.abs(weights)):
        span = f"{ratio[i]:.2f}" if np.isfinite(ratio[i]) else "inf"
        print(f"{names[i]}\t{weights[i]:.4f}\t{folds[:, i].min():.4f}\t{folds[:, i].max():.4f}\t"
              f"{'same' if same[i] else 'FLIP'}\t{span}")


def main():
    print(__doc__, flush=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features-only", action="store_true", help="run part B independently")
    args = parser.parse_args()
    docs = load_docs(split="dev")
    counts = Counter(d.label for d in docs)
    print("Main DEV:", dict(counts), flush=True)
    if counts != {"human": 119, "llm": 133}:
        raise ValueError("Expected 119 human and 133 model DEV texts")
    reports = analyze_docs(docs)
    y = np.array([int(d.label == "llm") for d in docs])
    folds = fold_ids(docs)
    score = np.array([r.score for r in reports])
    production = score >= [FICTION_NOTICEABLE_AT if d.mode == "fiction" else NOTICEABLE_AT
                           for d in docs]
    print("Current mode cutoffs:", production[y == 0].sum(), production[y == 1].sum())
    methods = {"hand": (score[:, None], False)}
    if not args.features_only:
        numbers = cached_numbers(docs, CACHE)
        methods["negative Binoculars"] = (-numbers[:, None], False)
        methods["combined"] = (np.column_stack((score, numbers)), True)

    dictionary_ids = {m.id for m in load_markers()}
    values = [features(r, dictionary_ids) for r in reports]
    names = sorted(set().union(*(v.keys() for v in values)))
    x = np.array([[v.get(name, 0.) for name in names] for v in values])
    print("identical columns:", identical_pairs(names, x) or "none")
    methods["features"] = (x, True)
    hand_auc = None
    for name, (matrix, learned) in methods.items():
        stats, fold_w = evaluate(matrix, y, folds, learned)
        if name == "hand":
            hand_auc = stats["auc"]
        choice = first_within_budget([
            ("train budget", stats["train_cut_h"], stats["train_cut_m"]),
            ("p94", stats["p94_h"], stats["p94_m"]),
            ("nested94", stats["nested94_h"], stats["nested94_m"]),
            ("above all train", stats["max_h"], stats["max_m"]),
        ])
        gain = None if hand_auc is None else stats["auc"] - hand_auc
        print(name, json.dumps(stats), "choice", choice, "auc_gain", gain)
        if learned:
            intercept, weights = fit(matrix, y)
            keys = names if name == "features" else ["score", "binoculars"]
            model = {"intercept": intercept, "weights": dict(zip(keys, weights.tolist(), strict=True))}
            data = json.dumps(model, separators=(",", ":"), allow_nan=False).encode()
            CACHE.mkdir(parents=True, exist_ok=True)
            (CACHE / f"{name}-model.json").write_bytes(data)
            print(f"{name} full DEV refit {len(data)} bytes:", data.decode())
            print_stability(keys, weights, fold_w)


if __name__ == "__main__":
    main()
