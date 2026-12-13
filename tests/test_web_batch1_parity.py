"""The three batch-1 rules in engine.js match the Python detector."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze

NODE = shutil.which("node")
ENGINE = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "engine.js"
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]); const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const c = E.compile(data.markers); const out = [];
for (const j of jobs) {
  const r = E.analyze(j.text, data, c, {mode: 'general', detectors: true});
  out.push(r.matches.filter(m => m.id.startsWith('rule-')).map(m => m.id + ':' + m.start).sort());
}
console.log(JSON.stringify(out));
"""

TEXTS = [
    " ".join(["Go now."] * 8),
    " ".join(["Go now."] * 7),
    " ".join(["The afternoon stayed warm and very quiet."] * 8),
    "Hello there. The result is clear: the study found a pattern that supports the claim in full.",
    "Figure 1: the chart shows the result that supports the main claim here today.",
    "Meet at 3:00 and then the team found a result that supports the claim in the report.",
    "Hello. This is not a costume at all but the real coat.",
    "This is not only a coat but a real one from the hall.",
    " ".join(["Go\nnow."] * 8),
    "By Anna\nSmith in March the lane stayed quiet.",
]


def test_rule_spans_match_python(tmp_path):
    from clichefix.export_web import build_data

    data, _ = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps([{"text": t} for t in TEXTS]), encoding="utf-8")
    out = subprocess.run(
        [NODE, "-e", RUNNER, str(ENGINE), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
        capture_output=True, text=True, check=True, timeout=120)
    got = json.loads(out.stdout)
    for text, js_ids in zip(TEXTS, got, strict=True):
        want = sorted(f"{m.marker_id}:{m.start}" for m in analyze(text).matches if m.marker_id.startswith("rule-"))
        assert js_ids == want, text
