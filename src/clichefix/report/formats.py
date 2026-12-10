"""Machine formats with source locations: GitHub Actions annotations and SARIF 2.1.0 (code scanning)."""

from __future__ import annotations

import bisect

from .. import __version__
from ..models import Match, Report

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def line_starts(text: str) -> list[int]:
    starts = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def position(starts: list[int], offset: int) -> tuple[int, int]:
    """1-based (line, column) of a character offset."""
    line = bisect.bisect_right(starts, offset) - 1
    return line + 1, offset - starts[line] + 1


def _message(m: Match) -> str:
    msg = f"{m.text.strip()}: {m.explanation_en}"
    return msg + (f" Suggestion: {m.suggestion}" if m.suggestion else "")


def _escape_data(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_prop(s: str) -> str:
    return _escape_data(s).replace(":", "%3A").replace(",", "%2C")


def github_annotations(path: str, text: str, report: Report) -> list[str]:
    """One `::warning` (or `::notice` for weak hits) workflow command per flagged place."""
    starts = line_starts(text)
    out = []
    for m in report.matches:
        line, col = position(starts, m.start)
        end_line, end_col = position(starts, max(m.end - 1, m.start))
        level = "warning" if m.weight >= 2 else "notice"
        out.append(f"::{level} file={_escape_prop(path)},line={line},col={col},endLine={end_line},"
                   f"endColumn={end_col + 1},title={_escape_prop('clichefix ' + m.marker_id)}::{_escape_data(_message(m))}")
    return out


def sarif(results: list[tuple[str, str, Report]]) -> dict:
    """SARIF log for (path, text, report) triples. Whole-text signals have no location and are left out."""
    rules: dict[str, dict] = {}
    items = []
    for path, text, report in results:
        starts = line_starts(text)
        for m in report.matches:
            rules.setdefault(m.marker_id, {
                "id": m.marker_id, "shortDescription": {"text": m.explanation_en},
                "properties": {"category": m.category, "family": m.family}})
            line, col = position(starts, m.start)
            end_line, end_col = position(starts, max(m.end - 1, m.start))
            items.append({
                "ruleId": m.marker_id, "level": "warning" if m.weight >= 2 else "note",
                "message": {"text": _message(m)},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": path.replace("\\", "/")},
                    "region": {"startLine": line, "startColumn": col, "endLine": end_line, "endColumn": end_col + 1}}}]})
    return {"$schema": SARIF_SCHEMA, "version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "clichefix", "version": __version__,
                            "informationUri": "https://pypi.org/project/clichefix/",
                            "rules": list(rules.values())}},
        "results": items}]}
