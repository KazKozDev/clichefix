"""A baseline file: findings that already exist stay quiet, only new ones count (for CI on old text).

Each finding is fingerprinted by marker id, matched text and the text of its line, not by line number, so adding or
removing lines above does not turn old findings into new ones. Whole-text signals are kept by id. A fingerprint seen
twice in the baseline silences two findings, so a third copy is new.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path

from .models import Report
from .report.formats import line_starts, position
from .scoring import contributions, label_for, score_matches

DEFAULT_FILE = ".clichefix-baseline.json"
STDIN_KEY = "<stdin>"
_SPACE = re.compile(r"\s+")


class BaselineError(RuntimeError):
    pass


def file_key(path: str | Path | None) -> str:
    """Stable key for a file: relative to the working folder, with forward slashes."""
    if path is None:
        return STDIN_KEY
    return Path(os.path.relpath(path)).as_posix()


def _norm(s: str) -> str:
    return _SPACE.sub(" ", s).strip().lower()


def _digest(*parts: str) -> str:
    return hashlib.sha1("\x00".join(parts).encode("utf-8"), usedforsecurity=False).hexdigest()[:16]


def fingerprints(report: Report, text: str) -> list[str]:
    """One fingerprint per finding, in report order, then one per whole-text signal."""
    starts = line_starts(text)
    lines = text.split("\n")
    out = []
    for m in report.matches:
        line_no = position(starts, m.start)[0]
        out.append(_digest("m", m.marker_id, _norm(m.text), _norm(lines[line_no - 1])))
    out += [_digest("s", s.id) for s in report.signals]
    return out


def build(items: list[tuple[str, str, Report]], version: str, dictionary_version: str) -> dict:
    files = {key: dict(Counter(fingerprints(report, text))) for key, text, report in items}
    return {"version": 1, "clichefix_version": version, "dictionary_version": dictionary_version,
            "files": {k: v for k, v in sorted(files.items()) if v}}


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BaselineError(f"baseline file {path} not found; create it with --update-baseline") from exc
    except (OSError, ValueError) as exc:
        raise BaselineError(f"cannot read baseline file {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("files"), dict):
        raise BaselineError(f"{path} is not a clichefix baseline file (version 1)")
    return data


def only_new(report: Report, text: str, data: dict, key: str) -> Report:
    """Drop findings that the baseline already knows for this file; rescore from what is left."""
    known = Counter(data["files"].get(key, {}))
    if not known:
        return report
    starts = line_starts(text)
    lines = text.split("\n")
    kept_matches = []
    skipped = 0
    for m in report.matches:
        line_no = position(starts, m.start)[0]
        fp = _digest("m", m.marker_id, _norm(m.text), _norm(lines[line_no - 1]))
        if known[fp] > 0:
            known[fp] -= 1
            skipped += 1
        else:
            kept_matches.append(m)
    kept_signals = []
    for s in report.signals:
        fp = _digest("s", s.id)
        if known[fp] > 0:
            known[fp] -= 1
            skipped += 1
        else:
            kept_signals.append(s)
    if not skipped:
        return report
    score, cats, density = score_matches(kept_matches, report.words, kept_signals)
    note = f"{skipped} known finding(s) from the baseline are not counted; only new ones are scored."
    return replace(report, matches=kept_matches, signals=kept_signals, score=score, label=label_for(score, report.mode),
                   category_scores=cats, density_per_1000=density,
                   contributions=contributions(kept_matches, report.words, kept_signals),
                   warnings=[*report.warnings, note])
