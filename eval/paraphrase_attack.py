"""How much does the score drop when a model paraphrases a model-written text?

    python eval/paraphrase_attack.py [--n 60] [--seed 7] [--model auto] [--temperature 0.7]

Paraphrases go through the local OpenAI-compatible router (only the `auto` route
exists; the exact provider and model behind each answer are recorded from the
response). Paraphrases are cached under eval/results/paraphrase_cache/ so reruns
do not call the API again. Timeouts and HTTP errors raise ParaphraseError and
abort the run: nothing is silently skipped. Scores use analyze() in each text's
own genre mode; flags are noticeable-or-worse at the mode-correct cut-off
(29 for fiction, 40 otherwise). Rule-based attacks from eval/attacks.py run on
the same texts for comparison. Report only: nothing is fitted or changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import urllib.request
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from attacks import ATTACKS
from evallib import analyze_docs, load_docs

from clichefix.scoring import label_for

ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
CACHE = Path(__file__).resolve().parent / "results" / "paraphrase_cache"
PROMPT = ("Paraphrase the following text. Keep the meaning, the genre and roughly "
          "the same length. Output only the paraphrased text.\n\n")
TIMEOUT = 120


class ParaphraseError(Exception):
    """The router did not return a usable paraphrase (timeout, HTTP error, bad payload)."""


def build_request(text: str, model: str = "auto", temperature: float = 0.7) -> dict:
    return {"model": model, "temperature": temperature,
            "messages": [{"role": "user", "content": PROMPT + text}]}


def parse_response(data: dict) -> tuple[str, dict]:
    if isinstance(data, dict) and data.get("error"):
        raise ParaphraseError(f"router error: {data['error']}")
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ParaphraseError(f"bad router response: {data!r:.200}") from exc
    text = content.strip() if isinstance(content, str) else ""
    if not text:
        raise ParaphraseError("router returned empty content")
    router = data.get("router") or {}
    return text, {"provider": router.get("provider"), "model": router.get("model")}


def fetch_paraphrase(text: str, model: str = "auto", temperature: float = 0.7,
                     timeout: float = TIMEOUT) -> tuple[str, dict]:
    """POST one paraphrase request; every failure raises ParaphraseError."""
    body = json.dumps(build_request(text, model, temperature)).encode()
    req = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except TimeoutError as exc:
        raise ParaphraseError(f"router timeout after {timeout}s") from exc
    except urllib.error.HTTPError as exc:
        raise ParaphraseError(f"router HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ParaphraseError(f"router unreachable: {exc.reason}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ParaphraseError(f"router returned non-JSON: {exc}") from exc
    return parse_response(data)


def cache_key(text: str, model: str, temperature: float, prompt: str = PROMPT) -> str:
    payload = json.dumps(
        {"model": model, "temperature": temperature, "prompt": prompt, "text": text},
        ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _legacy_key(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _read_cache(path: Path) -> dict | None:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        print(f"paraphrase cache {path.name} unreadable ({exc}); refetching", file=sys.stderr)
        return None
    if not isinstance(saved, dict) or "text" not in saved or "meta" not in saved:
        print(f"paraphrase cache {path.name} unreadable (missing text); refetching", file=sys.stderr)
        return None
    return saved


def _legacy_hit(saved: dict, model: str, temperature: float) -> bool:
    """Files named by sha1(text) are the auto / 0.7 cache. Any other setting misses."""
    if model != "auto" or temperature != 0.7:
        return False
    return saved.get("model", "auto") == "auto" and saved.get("temperature", 0.7) == 0.7


def get_paraphrase(text: str, model: str, temperature: float, cache_dir: Path = CACHE) -> tuple[str, dict, bool]:
    """Cached paraphrase; a corrupt cache file warns to stderr and refetches (never silent)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cache_key(text, model, temperature)}.json"
    if path.exists():
        saved = _read_cache(path)
        if saved is not None:
            return saved["text"], saved["meta"], True
    legacy = cache_dir / f"{_legacy_key(text)}.json"
    if legacy != path and legacy.exists():
        saved = _read_cache(legacy)
        if saved is not None and _legacy_hit(saved, model, temperature):
            return saved["text"], saved["meta"], True
    text_out, meta = fetch_paraphrase(text, model, temperature)
    path.write_text(json.dumps({
        "text": text_out, "meta": meta, "model": model,
        "temperature": temperature, "prompt": PROMPT,
    }), encoding="utf-8")
    return text_out, meta, False


def select_texts(docs: list, n: int, seed: int):
    """Stratified sample over (genre, model): round-robin after shuffling within strata."""
    rng = random.Random(seed)
    strata: dict[tuple[str, str], list] = {}
    for d in docs:
        strata.setdefault((d.genre, d.model), []).append(d)
    for members in strata.values():
        rng.shuffle(members)
    keys = sorted(strata)
    out: list = []
    pools = {k: list(v) for k, v in strata.items()}
    while len(out) < n and any(pools.values()):
        for k in keys:
            if pools[k] and len(out) < n:
                out.append(pools[k].pop(0))
    if len(out) < n:
        raise ParaphraseError(f"only {len(out)}/{n} texts available")
    return out


def group_key(meta: dict) -> str:
    """Backend label for one paraphrase answer, e.g. 'mistral/codestral-latest'."""
    return f"{meta.get('provider')}/{meta.get('model')}"


def is_flagged(score: int, mode: str) -> bool:
    return label_for(score, mode) in ("noticeable", "strong")


def report(name: str, before: list[int], after: list[int], modes: list[str]) -> None:
    drops = [b - a for b, a in zip(before, after)]
    fb = sum(is_flagged(s, m) for s, m in zip(before, modes))
    fa = sum(is_flagged(s, m) for s, m in zip(after, modes))
    fell = sum(b and not a for b, a in zip([is_flagged(s, m) for s, m in zip(before, modes)],
                                           [is_flagged(s, m) for s, m in zip(after, modes)]))
    print(f"{name}: n={len(before)} mean {statistics.mean(before):.1f} -> {statistics.mean(after):.1f} "
          f"| median drop {statistics.median(drops):.1f} | flagged {fb} -> {fa} (fell below: {fell})")


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--model", default="auto")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--cache-dir", type=Path, default=CACHE)
    args = ap.parse_args()

    docs = [d for d in load_docs(split="dev") if d.label == "llm"]
    sample = select_texts(docs, args.n, args.seed)
    print(f"{len(sample)} model texts from main dev ({', '.join(sorted({d.genre for d in sample}))}; "
          f"{', '.join(sorted({d.model for d in sample}))})")

    paras, providers = [], []
    for d in sample:
        text, meta, _cached = get_paraphrase(d.text, args.model, args.temperature, args.cache_dir)
        paras.append(replace(d, text=text))
        providers.append(f"{meta.get('provider')}/{meta.get('model')}")
    from collections import Counter
    print(f"paraphrased by: {dict(Counter(providers))} (cached hits reuse earlier answers)")

    base = [r.score for r in analyze_docs(sample)]
    new = [r.score for r in analyze_docs(paras)]
    modes = [d.mode for d in sample]
    report("model paraphrase", base, new, modes)
    groups: dict[str, list[int]] = {}
    for i, m in enumerate(providers):
        groups.setdefault(m, []).append(i)
    for name in sorted(groups, key=lambda k: -len(groups[k])):
        idx = groups[name]
        report(f"  via {name} (n={len(idx)})", [base[i] for i in idx],
               [new[i] for i in idx], [modes[i] for i in idx])

    rng = random.Random(args.seed)
    for name, attack in ATTACKS.items():
        if name == "none":
            continue
        changed = [replace(d, text=attack(d.text, rng)) for d in sample]
        attacked = [r.score for r in analyze_docs(changed)]
        report(f"rule: {name}", base, attacked, modes)


if __name__ == "__main__":
    main()
