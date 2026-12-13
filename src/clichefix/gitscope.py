"""Limit a report to lines changed since a git revision (for pull request checks)."""

from __future__ import annotations

import re
import subprocess
from dataclasses import replace
from pathlib import Path

from .models import Report
from .report.formats import line_starts, position
from .scoring import contributions, label_for, score_matches

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


class GitScopeError(RuntimeError):
    pass


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitScopeError(f"cannot run git: {exc}") from exc


def added_lines(rev: str, path: Path) -> set[int] | None:
    """1-based line numbers added or changed in `path` since `rev` (working tree included).
    None means the whole file counts: it is not tracked yet, so every line is new."""
    path = Path(path).resolve()
    cwd = path.parent
    tracked = _git(["ls-files", "--error-unmatch", "--", path.name], cwd)
    if tracked.returncode != 0:
        return None
    diff = _git(["diff", "--unified=0", "--no-color", rev, "--", path.name], cwd)
    if diff.returncode != 0:
        raise GitScopeError(f"git diff {rev} failed: {diff.stderr.strip() or 'is this a git repository, and does the revision exist?'}")
    lines: set[int] = set()
    for m in _HUNK.finditer(diff.stdout):
        start, count = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
        lines.update(range(start, start + count))
    return lines


def restrict(report: Report, text: str, lines: set[int] | None) -> Report:
    """Keep only hits that start on `lines`; whole-text signals are dropped (they have no line); rescore."""
    if lines is None:
        return report
    starts = line_starts(text)
    kept = [m for m in report.matches if position(starts, m.start)[0] in lines]
    score, cats, density = score_matches(kept, report.words, [])
    return replace(report, matches=kept, signals=[], score=score, label=label_for(score, report.mode), category_scores=cats,
                   density_per_1000=density, contributions=contributions(kept, report.words, []),
                   warnings=[*report.warnings, "Only changed lines are scored; whole-text signals are off."])
