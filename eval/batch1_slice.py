"""One confirmation of a sealed pool slice or a named stage-1 set.

A stage-1 set is opened only by --sealed-set, and only once. The cap is today's
shipped human flags on that same set. The dev counts 7 and 2 are not scaled.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from batch1_frozen import CONFIRM_RULE, FROZEN, frozen_complete
from batch1_markers import hits_from_markers
from batch1_score import (
    Prepared,
    _fmt,
    _logistic_flags,
    genre_packs,
    hand_flag,
    pack,
    score_rows,
)
from evallib import GENRE_MODE, META_FIELDS, Doc

from clichefix import analyze

_SEALED = ("holdout", "corpus_fresh", "corpus_wp_holdout")
# Stage 1. Stated before either folder is opened. A one-genre set uses that genre.
ALLOWED_SEALED = ("corpus_wp_holdout", "corpus_targeted_holdout2")
SEALED_CAP_RULE = (
    "On a sealed set, including a one-genre set, human flags of hand and logistic "
    "must not exceed today's shipped human flags on that same set. "
    "The dev counts 7 and 2 are not scaled by size. "
    + CONFIRM_RULE
)


def refuse_unsealed(path: Path) -> None:
    """Reject a resolved path that sits in a holdout, fresh, or wp-holdout folder."""
    resolved = Path(path).resolve()
    for part in resolved.parts:
        if any(token in part for token in _SEALED):
            raise SystemExit(f"refusing {resolved}")


def result_path(root: Path, n: int) -> Path:
    return Path(root) / "results" / f"batch1_slice{n}.json"


def sealed_result_path(root: Path, name: str) -> Path:
    return Path(root) / "results" / f"batch1_{name}.json"


def files_sha256(names: list[str]) -> str:
    return hashlib.sha256("\n".join(names).encode()).hexdigest()


def slice_corpus(root: Path, n: int) -> Path:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise SystemExit("pool slice must be a positive integer")
    pool = (Path(root) / "pool").resolve()
    path = (pool / f"slice_{n}").resolve()
    refuse_unsealed(path)
    if not path.is_relative_to(pool) or path.name != f"slice_{n}":
        raise SystemExit("refusing: not a pool slice")
    meta = path / "meta.csv"
    if not meta.is_file():
        raise SystemExit("refusing: slice has no meta.csv")
    labels = {row.get("label") for row in csv.DictReader(meta.open(encoding="utf-8"))}
    if "human" not in labels or "llm" not in labels:
        raise SystemExit("refusing: slice meta needs both human and model rows")
    return path


def assert_wiki(frozen: dict, path: Path | None) -> None:
    from batch1_markers import wiki_proposal

    if path is None:
        if frozen.get("wiki"):
            raise SystemExit("refusing: frozen wiki markers but no report path was given")
        return
    if not path.exists():
        if frozen.get("wiki"):
            raise SystemExit("refusing: frozen wiki markers but the report is missing")
        return
    try:
        proposal = wiki_proposal(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise SystemExit(f"refusing: {exc}") from exc
    if proposal != frozen.get("wiki"):
        raise SystemExit("refusing: wiki report is not the frozen wiki list")


def slice_verdict(shipped: dict, hand: dict, logistic: dict) -> dict[str, str]:
    """PASS/FAIL for one slice. The bar is the shipped human count, plus the 0.02 AUC margin."""
    from batch1_frozen import AUC_MARGIN

    hand_pass = hand["human_flags"] <= shipped["human_flags"]
    margin = (
        hand["auc"] is not None and logistic["auc"] is not None
        and logistic["auc"] >= hand["auc"] + AUC_MARGIN
    )
    logistic_pass = logistic["human_flags"] <= shipped["human_flags"] and margin
    return {
        "shipped": "BASE",
        "hand": "PASS" if hand_pass else "FAIL",
        "logistic": "PASS" if logistic_pass else "FAIL",
    }


def _read_slice(corpus: Path, *, allow_sealed: bool = False) -> tuple[list[Doc], int, list[str]]:
    missing = 0
    docs: list[Doc] = []
    names: list[str] = []
    with (corpus / "meta.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            genre = row.get("genre") or ""
            if genre not in GENRE_MODE:
                raise SystemExit(f"unknown genre {genre!r} in {row.get('file')}")
            derived = GENRE_MODE[genre]
            stated = (row.get("mode") or "").strip()
            if stated and stated != derived:
                raise SystemExit(
                    f"{row.get('file')}: mode {stated!r} does not match genre {genre!r} ({derived})"
                )
            name = row.get("file") or ""
            names.append(name)
            raw = corpus / name
            try:
                resolved = raw.resolve(strict=True)
            except OSError:
                missing += 1
                continue
            if not allow_sealed:
                refuse_unsealed(resolved)
            if not resolved.is_relative_to(corpus.resolve()):
                raise SystemExit(f"refusing: {name} resolves outside the slice")
            if allow_sealed:
                inside = resolved.relative_to(corpus.resolve())
                for part in inside.parts:
                    if any(token in part for token in _SEALED):
                        raise SystemExit(f"refusing {resolved}")
            try:
                text = resolved.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                missing += 1
                continue
            doc = Doc(**{key: row.get(key, "") or "" for key in META_FIELDS})
            if doc.label not in ("human", "llm"):
                raise SystemExit(f"{doc.file}: label must be human or llm, got {doc.label!r}")
            doc.text = text
            docs.append(doc)
    return docs, missing, names


def _rows(docs: list[Doc], markers: list[dict]) -> list[Prepared]:
    rows = []
    for doc in docs:
        report = analyze(doc.text, mode=doc.mode)
        row = Prepared(
            doc.label, doc.genre, doc.mode, report.words, report.score,
            report.matches, report.signals, doc.text, doc, [],
        )
        row.hits = hits_from_markers(doc.text, markers)
        rows.append(row)
    return rows


def _print_score(title: str, verdict: str, overall: dict, genres: dict, note: str = "") -> None:
    print(f"{title} {verdict}: {_fmt(overall)}{note}", flush=True)
    for genre, stats in genres.items():
        print(f"  {genre}: {_fmt(stats)}", flush=True)


def run_pool(n: int, frozen: dict | None = None, root: Path | None = None,
             wiki_path: Path | None = None) -> None:
    from evallib import ROOT

    frozen = FROZEN if frozen is None else frozen
    if not frozen_complete(frozen):
        raise SystemExit("refusing: FROZEN is incomplete")
    assert_wiki(frozen, wiki_path)
    base = ROOT if root is None else Path(root)
    saved = result_path(base, n)
    if saved.exists():
        raise SystemExit(f"refusing: {saved} already exists")
    corpus = slice_corpus(base, n)
    docs, missing, names = _read_slice(corpus)
    print(f"missing: {missing}", flush=True)
    if missing:
        raise SystemExit(f"refusing: missing: {missing}")
    markers = [*frozen["markers"], *frozen["wiki"]]
    rows = _rows(docs, markers)
    shipped_scores = [row.base for row in rows]
    hand_scores, _dropped = score_rows(rows, {marker["id"] for marker in markers})
    logistic_scores, flag_at = _logistic_flags(rows, frozen)
    shipped = pack(rows, shipped_scores, hand_flag)
    hand = pack(rows, hand_scores, hand_flag)
    logistic = pack(rows, logistic_scores, flag_at)
    verdict = slice_verdict(shipped, hand, logistic)
    print("RULE", CONFIRM_RULE, flush=True)
    _print_score("shipped", verdict["shipped"], shipped, genre_packs(rows, shipped_scores, hand_flag))
    _print_score("hand", verdict["hand"], hand, genre_packs(rows, hand_scores, hand_flag))
    threshold = frozen["cuts"]["threshold"]
    _print_score(
        "logistic", verdict["logistic"], logistic,
        genre_packs(rows, logistic_scores, flag_at),
        f" (score > {threshold})",
    )
    payload = {
        "slice": n,
        "missing": missing,
        "files": names,
        "files_sha256": files_sha256(names),
        "rule": CONFIRM_RULE,
        "verdict": verdict,
        "shipped": shipped,
        "hand": hand,
        "logistic": logistic,
        "threshold": threshold,
    }
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(payload), encoding="utf-8")


def sealed_corpus(folder: str | Path, root: Path | None = None) -> tuple[Path, Path]:
    """Return (result root, set directory). Unknown names fail before a real folder is opened."""
    from evallib import ROOT

    raw = Path(folder)
    if root is None:
        if raw.name not in ALLOWED_SEALED:
            raise SystemExit(f"refusing: {raw.name} is not a stage-1 sealed set")
        base = ROOT
        corpus = (base / raw.name).resolve()
        if corpus.name not in ALLOWED_SEALED or not corpus.is_relative_to(base.resolve()):
            raise SystemExit(f"refusing: {corpus}")
    else:
        base = Path(root).resolve()
        corpus = raw.resolve() if raw.is_absolute() else (base / raw).resolve()
        if corpus.is_relative_to(ROOT.resolve()):
            raise SystemExit("refusing: a test root must not open a repo sealed set")
        if not corpus.is_relative_to(base):
            raise SystemExit(f"refusing: {corpus} escapes the root")
    meta = corpus / "meta.csv"
    if not meta.is_file():
        raise SystemExit("refusing: sealed set has no meta.csv")
    labels = {row.get("label") for row in csv.DictReader(meta.open(encoding="utf-8"))}
    if "human" not in labels or "llm" not in labels:
        raise SystemExit("refusing: sealed set meta needs both human and model rows")
    return base, corpus


def run_sealed(folder: str | Path, frozen: dict | None = None, root: Path | None = None,
               wiki_path: Path | None = None) -> None:
    """Score one stage-1 set once. The cap is the shipped human count on that set."""
    frozen = FROZEN if frozen is None else frozen
    if not frozen_complete(frozen):
        raise SystemExit("refusing: FROZEN is incomplete")
    assert_wiki(frozen, wiki_path)
    base, corpus = sealed_corpus(folder, root)
    saved = sealed_result_path(base, corpus.name)
    if saved.exists():
        raise SystemExit(f"refusing: {saved} already exists")
    docs, missing, names = _read_slice(corpus, allow_sealed=True)
    print(f"missing: {missing}", flush=True)
    if missing:
        raise SystemExit(f"refusing: missing: {missing}")
    markers = [*frozen["markers"], *frozen["wiki"]]
    rows = _rows(docs, markers)
    shipped_scores = [row.base for row in rows]
    hand_scores, _dropped = score_rows(rows, {marker["id"] for marker in markers})
    logistic_scores, flag_at = _logistic_flags(rows, frozen)
    shipped = pack(rows, shipped_scores, hand_flag)
    hand = pack(rows, hand_scores, hand_flag)
    logistic = pack(rows, logistic_scores, flag_at)
    verdict = slice_verdict(shipped, hand, logistic)
    print("CAP", SEALED_CAP_RULE, flush=True)
    print("RULE", CONFIRM_RULE, flush=True)
    _print_score("shipped", verdict["shipped"], shipped, genre_packs(rows, shipped_scores, hand_flag))
    _print_score("hand", verdict["hand"], hand, genre_packs(rows, hand_scores, hand_flag))
    threshold = frozen["cuts"]["threshold"]
    _print_score(
        "logistic", verdict["logistic"], logistic,
        genre_packs(rows, logistic_scores, flag_at),
        f" (score > {threshold})",
    )
    payload = {
        "set": corpus.name,
        "missing": missing,
        "files": names,
        "files_sha256": files_sha256(names),
        "rule": CONFIRM_RULE,
        "cap": SEALED_CAP_RULE,
        "verdict": verdict,
        "shipped": shipped,
        "hand": hand,
        "logistic": logistic,
        "threshold": threshold,
    }
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(payload), encoding="utf-8")
