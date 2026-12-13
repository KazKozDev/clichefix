"""What the other linters flag on the main-corpus dev split, beside clichefix.

Same score direction as eval/compare_tools.py: higher means more slop.
slop-guard and slopvac publish 100 as clean, so those scores are flipped.
Only split=dev is opened. Holdout, fresh, targeted holdout, wp holdout and pool stay closed.

    eval/results/toolvenvs/cmp312/bin/python eval/compare_flags.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from evallib import auc, caught_at, load_docs, split_scores

MIN_HIT = 4


def _words(text: str) -> set[str]:
    return {word for word in text.casefold().split() if len(word) >= 5}


def uncovered(tool_hits: list[str], our_hits: list[str]) -> list[str]:
    """Tool spans clichefix did not also mark in this text.

    Covered when one span contains the other, or they share a word of 5+ letters.
    Spans shorter than four characters are dropped.
    """
    ours = [" ".join(hit.split()).casefold() for hit in our_hits if hit.strip()]
    our_words = [(_words(hit), hit) for hit in ours]
    extra: list[str] = []
    seen: set[str] = set()
    for raw in tool_hits:
        hit = " ".join(raw.split())
        if len(hit) < MIN_HIT:
            continue
        low = hit.casefold()
        words = _words(low)
        covered = any(
            low in ours_hit or (len(ours_hit) >= MIN_HIT and ours_hit in low) or bool(words & theirs)
            for theirs, ours_hit in our_words
        )
        if covered or low in seen:
            continue
        seen.add(low)
        extra.append(hit)
    return extra


def _dev_docs():
    docs = load_docs(split="dev")
    for doc in docs:
        if doc.split != "dev" or "holdout" in doc.file or doc.file.startswith("pool"):
            raise SystemExit(f"refusing {doc.file}")
    human = sum(doc.label == "human" for doc in docs)
    model = sum(doc.label == "llm" for doc in docs)
    if (human, model) != (119, 133):
        raise SystemExit(f"dev split is {human} human / {model} model, expected 119/133")
    return docs


def _slopvac(text: str) -> tuple[float, bool, list[tuple[str, str]]]:
    binary = os.environ.get("SLOPVAC_BIN") or str(Path(sys.executable).parent / "slopvac")
    out = subprocess.run(
        [binary, "lint", "--stdin", "--language", "markdown", "--format", "json"],
        input=text, capture_output=True, text=True, check=False, timeout=120,
    )
    if not out.stdout:
        raise SystemExit(f"slopvac produced no JSON (exit {out.returncode}): {out.stderr[:200]}")
    data = json.loads(out.stdout)
    hits = []
    for doc in data["documents"]:
        for finding in doc["findings"]:
            hits.append((finding.get("rule_id") or "", finding.get("matched_text") or ""))
    summary = data["summary"]
    return 100.0 - float(summary["score"]), not summary["passed"], hits


def _one(tool: str, text: str) -> tuple[float, bool, list[tuple[str, str]]]:
    if tool == "slop-guard":
        from slop_guard import analyze_text

        payload = analyze_text(text)
        hits = [(item["rule"], item.get("match") or "") for item in payload["violations"]]
        return 100.0 - float(payload["score"]), payload["band"] != "clean", hits
    if tool == "defluff":
        from defluff import detect

        report = detect(text)
        hits = [(",".join(span.categories), span.text) for span in report.spans]
        return 100.0 * report.slop_score, report.slop_score > 0.08, hits
    if tool == "slopvac":
        return _slopvac(text)
    raise SystemExit(f"unknown tool {tool}")


def _rates(docs, flagged: list[bool]) -> tuple[int, int]:
    human = sum(flag and doc.label == "human" for doc, flag in zip(docs, flagged, strict=True))
    model = sum(flag and doc.label == "llm" for doc, flag in zip(docs, flagged, strict=True))
    return human, model


def main() -> None:
    from clichefix import analyze

    docs = _dev_docs()
    ours_scores = []
    ours_flags = []
    ours_hits = []
    started = time.perf_counter()
    for doc in docs:
        report = analyze(doc.text, mode=doc.mode)
        ours_scores.append(float(report.score))
        ours_flags.append(report.label in ("noticeable", "strong"))
        ours_hits.append([match.text for match in report.matches])
    ours_seconds = time.perf_counter() - started
    tools = {}
    for name in ("slop-guard", "defluff", "slopvac"):
        scores, flags, examples = [], [], []
        started = time.perf_counter()
        for doc, our in zip(docs, ours_hits, strict=True):
            score, flagged, hits = _one(name, doc.text)
            scores.append(score)
            flags.append(flagged)
            for rule, phrase in hits:
                if phrase in uncovered([phrase], our):
                    examples.append({
                        "label": doc.label, "genre": doc.genre, "rule": rule, "phrase": phrase[:80],
                    })
        tools[name] = {
            "seconds": round(time.perf_counter() - started, 1),
            "scores": scores,
            "flags": flags,
            "examples": examples,
        }
    rows = [("clichefix", ours_scores, ours_flags, ours_seconds, [])]
    for name, item in tools.items():
        rows.append((name, item["scores"], item["flags"], item["seconds"], item["examples"]))
    print(f"dev texts: {len(docs)} (119 human, 133 model)")
    print(f"{'tool':12} {'AUC':>6} {'@5%FP':>7} {'human':>10} {'model':>10} {'seconds':>8}")
    shown = {}
    for name, scores, flags, seconds, examples in rows:
        human_s, model_s = split_scores(docs, scores)
        human_n, model_n = _rates(docs, flags)
        print(f"{name:12} {auc(model_s, human_s):6.3f} {caught_at(human_s, model_s, 0.05):7.0%} "
              f"{human_n:3}/119 {model_n:3}/133 {seconds:8.1f}")
        picked = _pick(examples)
        shown[name] = picked
        for example in picked:
            print(f"  eg {example['label']:5} {example['genre']:10} {example['rule']}: {example['phrase']}")
    Path("eval/results/compare_flags.json").write_text(json.dumps(shown, indent=2), encoding="utf-8")


def _pick(examples: list[dict], n: int = 5) -> list[dict]:
    """Five short extras: human texts first, then a new rule, then a shorter phrase."""
    pool = [item for item in examples if MIN_HIT <= len(item["phrase"]) <= 48]
    pool.sort(key=lambda item: (item["label"] != "human", len(item["phrase"])))
    chosen, seen_rules, seen_phrases = [], set(), set()
    for item in pool:
        if item["rule"] in seen_rules or item["phrase"].casefold() in seen_phrases:
            continue
        chosen.append(item)
        seen_rules.add(item["rule"])
        seen_phrases.add(item["phrase"].casefold())
        if len(chosen) == n:
            return chosen
    return chosen


if __name__ == "__main__":
    main()
