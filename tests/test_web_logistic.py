"""The page's logistic score matches the Python frozen dot product. Node required."""

import csv
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze
from clichefix.export_web import build_data
from clichefix.logistic import (
    THRESHOLD,
    load_logistic,
    logistic_flag,
    logistic_line,
    logistic_value,
)

NODE = shutil.which("node")
ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src" / "clichefix" / "web" / "engine.js"
LOGISTIC = ROOT / "src" / "clichefix" / "web" / "logistic.js"
FIX = Path(__file__).parent / "fixtures"
CORPUS = ROOT / "eval" / "corpus"
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]);
const L = require(process.argv[2]);
const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const jobs = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
const c = E.compile(data.markers);
const out = [];
for (const j of jobs) {
  const r = E.analyze(j.text, data, c, j.opts);
  const line = L.logisticLine(r.categories, r.contributions, data.logistic);
  out.push({value: line.value, flagged: line.flagged, text: line.text, note: line.note,
            score: r.score, categories: r.categories, contributions: r.contributions});
}
console.log(JSON.stringify(out));
"""

NOTE = "Frozen batch-1 model over the same features; it does not change the main score."


def js(jobs, tmp_path):
    data, _ = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps(jobs), encoding="utf-8")
    out = subprocess.run(
        [NODE, "-e", RUNNER, str(ENGINE), str(LOGISTIC), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
        capture_output=True, text=True, check=True, timeout=300)
    return json.loads(out.stdout)


def fixtures():
    llm = (FIX / "llm_essay.txt").read_text(encoding="utf-8")
    human = (FIX / "human_essay.txt").read_text(encoding="utf-8")
    md = ("# Getting Started\n\nWe delve into the rich tapestry of options. "
          "It is crucial to leverage a robust approach.\n\n## Conclusion\n\nOverall, it is all about balance.\n")
    return [("llm", llm), ("human", human), ("md", md)]


def dev_texts():
    meta = CORPUS / "meta.csv"
    if not meta.is_file():
        pytest.skip("eval/corpus/meta.csv is not present")
    rows = []
    with meta.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("split") != "dev":
                continue
            path = CORPUS / row["file"]
            if not path.is_file():
                pytest.skip("dev corpus texts are not checked out")
            rows.append(row)
    rows.sort(key=lambda r: r["file"])
    picked = []
    for label in ("human", "llm"):
        picked.extend([r for r in rows if r["label"] == label][:2])
    if len(picked) < 4:
        pytest.skip("fewer than 4 dev texts")
    return [(r["file"], (CORPUS / r["file"]).read_text(encoding="utf-8")) for r in picked]


def check(jobs, got):
    assert len(got) == len(jobs)
    for job, row in zip(jobs, got, strict=True):
        report = analyze(job["text"], mode=job["opts"].get("mode", "general"),
                         detectors=job["opts"].get("detectors", True))
        value = logistic_value(report)
        assert row["value"] == pytest.approx(value, abs=1e-9), job["name"]
        assert row["flagged"] is logistic_flag(value, THRESHOLD)
        assert row["score"] == report.score
        assert row["categories"] == report.category_scores
        assert row["contributions"] == report.contributions
        assert row["text"].startswith("Alternative score (logistic):")
        assert ("flagged" if row["flagged"] else "not flagged") in row["text"]
        assert row["note"] == NOTE
        assert logistic_line(value).endswith(NOTE)


def test_js_logistic_matches_python_on_fixtures(tmp_path):
    source = LOGISTIC.read_text(encoding="utf-8")
    assert "3.039639573142114" not in source
    record = load_logistic()
    assert record["threshold"] == THRESHOLD and len(record["weights"]) == 37
    jobs = [{"name": name, "text": text, "opts": {"mode": mode, "detectors": True}}
            for name, text in fixtures() for mode in ("auto", "general", "academic", "fiction")]
    check(jobs, js(jobs, tmp_path))


def test_js_logistic_matches_python_on_dev_texts(tmp_path):
    jobs = [{"name": name, "text": text, "opts": {"mode": "auto", "detectors": True}}
            for name, text in dev_texts()]
    check(jobs, js(jobs, tmp_path))
