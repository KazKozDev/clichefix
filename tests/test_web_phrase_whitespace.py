"""Parity: a phrase marker matches any whitespace run in the web engine, with the original span."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix.export_web import to_js_regex
from clichefix.matcher import find_matches
from clichefix.models import Marker

NODE = shutil.which("node")
ENGINE = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "engine.js"

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]); const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const c = E.compile(data.markers); const out = [];
for (const j of jobs) {
  out.push(E.findMatches(j.text, c).map(h => ({id: h.id, start: h.start, end: h.end, text: h.text})));
}
console.log(JSON.stringify(out));
"""

MARKER = Marker(
    id="phr-plays-a-role", category="phrasal", family="inflated-significance",
    kind="phrase", pattern="plays a role", weight=3, evidence="C",
    example="plays a role", explanation_en="stock phrase", suggestion="matters",
)
TEXTS = ("plays  a role", "plays a\nrole", "plays\ta role")


def js(texts, tmp_path):
    pat, cs = to_js_regex(MARKER)
    data = {"markers": [{"id": MARKER.id, "category": MARKER.category, "weight": MARKER.weight,
                         "js": pat, "cs": cs, "why": MARKER.explanation_en,
                         "suggestion": MARKER.suggestion, "exclude": []}]}
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps([{"text": t} for t in texts]), encoding="utf-8")
    out = subprocess.run([NODE, "-e", RUNNER, str(ENGINE), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
                         capture_output=True, text=True, check=True, timeout=60)
    return json.loads(out.stdout)


def test_phrase_whitespace_matches_python(tmp_path):
    got = js(TEXTS, tmp_path)
    for text, hits in zip(TEXTS, got, strict=True):
        want = find_matches(text, [MARKER])
        assert len(want) == 1 and want[0].text.split() == ["plays", "a", "role"]
        assert text[want[0].start:want[0].end] == want[0].text
        assert hits == [{"id": want[0].marker_id, "start": want[0].start, "end": want[0].end, "text": want[0].text}]
