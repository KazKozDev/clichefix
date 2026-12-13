"""Parity: web engine homoglyph folding matches the Python package."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze
from clichefix.export_web import build_data
from clichefix.homoglyphs import fold as py_fold
from clichefix.homoglyphs import mixed_alphabet_spans

NODE = shutil.which("node")
ENGINE = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "engine.js"

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]); const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')); const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const c = E.compile(data.markers); const out = [];
for (const j of jobs) {
  if (j.fn === 'analyze') { const r = E.analyze(j.text, data, c, j.opts);
    out.push({ids: r.matches.map(m => m.id + ':' + m.start).sort(), fold: E.fold(j.text)}); }
  else if (j.fn === 'fold') out.push(E.fold(j.text));
  else if (j.fn === 'spans') out.push(E.mixedAlphabetSpans(j.text));
}
console.log(JSON.stringify(out));
"""

# Cyrillic е in "delve", Cyrillic а in "tapestry", Greek omicron in "collaborate"
SAMPLES = [
    "We d\u0435lve into the rich tapestry of options.",
    "It is a t\u0430pestry of ideas.",
    "c\u03bfllaborate across the team",
    "plain English, nothing suspicious here",
    "Gr\u0435\u0441k and \u0421yrillic: р, с, е, о",
]


def js(jobs, tmp_path):
    data, _ = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps(jobs), encoding="utf-8")
    out = subprocess.run([NODE, "-e", RUNNER, str(ENGINE), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
                         capture_output=True, text=True, check=True, timeout=300)
    return json.loads(out.stdout)


def test_fold_matches_python(tmp_path):
    jobs = [{"fn": "fold", "text": s} for s in SAMPLES]
    got = js(jobs, tmp_path)
    for s, g in zip(SAMPLES, got):
        assert g == py_fold(s), s


def test_spans_match_python(tmp_path):
    jobs = [{"fn": "spans", "text": s} for s in SAMPLES]
    got = js(jobs, tmp_path)
    for s, g in zip(SAMPLES, got):
        assert g == [list(pair) for pair in mixed_alphabet_spans(s)], s  # JSON has no tuples


def test_analyze_flags_homoglyph_words(tmp_path):
    jobs = [{"fn": "analyze", "text": s, "opts": {"mode": "general", "detectors": False}} for s in SAMPLES]
    got = js(jobs, tmp_path)
    for s, g in zip(SAMPLES, got):
        r = analyze(s, mode="general", detectors=False)
        want = sorted(f"{m.marker_id}:{m.start}" for m in r.matches)
        assert g["ids"] == want, s
        assert g["fold"] == py_fold(s)
