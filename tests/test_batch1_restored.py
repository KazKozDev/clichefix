"""The three batch rules restored by decision: stock frame, scene opener, rule of three."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze
from clichefix.detectors.batch_rules import detect

NODE = shutil.which("node")
ENGINE = Path(__file__).resolve().parents[1] / "src" / "clichefix" / "web" / "engine.js"


def _ids(text: str) -> dict[str, list]:
    return {m.marker_id: m for m in detect(text) if m.marker_id in
            {"rule-stock_frame", "rule-scene_opener", "rule3"}}


def test_stock_frame_is_one_phrasal_hit_of_weight_3():
    text = "This study examined the sample."
    hit = _ids(text)["rule-stock_frame"]
    assert hit.category == "phrasal" and hit.weight == 3
    assert hit.start == text.index("This study examined")
    assert "Grade C" in hit.explanation_en and "dev error-rule list" in hit.explanation_en
    assert hit.suggestion
    assert "rule-stock_frame" not in _ids("This study was long and careful.")
    press = _ids("The lab today announced a result.")["rule-stock_frame"]
    assert press.text == "today announced"


def test_scene_opener_is_one_fiction_hit_of_weight_3():
    colour = "She learned the name of the river before dawn."
    hit = _ids(colour)["rule-scene_opener"]
    assert hit.category == "fiction" and hit.weight == 3
    assert hit.start == colour.index("learned the name of")
    assert "Grade C" in hit.explanation_en and "dev error-rule list" in hit.explanation_en
    byline = "By Anna in March the lane stayed quiet."
    by = _ids(byline)["rule-scene_opener"]
    assert by.start == 0 and by.text.startswith("By Anna")
    assert "rule-scene_opener" not in _ids("The lane stayed quiet in March.")
    general = analyze(colour, mode="general")
    fiction = analyze(colour, mode="fiction")
    assert next(m.weight for m in general.matches if m.marker_id == "rule-scene_opener") == pytest.approx(0.9)
    assert next(m.weight for m in fiction.matches if m.marker_id == "rule-scene_opener") == pytest.approx(4.5)


def test_rule3_is_the_whole_sentence_and_not_str_triads():
    whole = "Warm bread, cold rain, and a quiet hall."
    hits = [m for m in detect(whole) if m.marker_id == "rule3"]
    assert len(hits) == 1 and hits[0].category == "structural" and hits[0].weight == 3
    assert hits[0].start == 0
    assert "Grade C" in hits[0].explanation_en and "Wikipedia" in hits[0].explanation_en
    assert hits[0].suggestion
    embedded = "We bought warm bread, cold rain, and a quiet hall, then left."
    assert not any(m.marker_id == "rule3" for m in detect(embedded))
    assert not any(s.id == "str-triads" for s in analyze(whole).signals)
    pair = "Alpha stone, gamma field, or epsilon ridge. Warm bread, cold rain, and a quiet hall."
    assert [m.start for m in detect(pair) if m.marker_id == "rule3"] == [0, pair.index("Warm bread")]


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_web_spans_match_the_three_restored_rules(tmp_path):
    from clichefix.export_web import build_data

    texts = [
        "This study examined the sample.",
        "This study was long and careful.",
        "She learned the name of the river before dawn.",
        "By Anna in March the lane stayed quiet.",
        "The lane stayed quiet in March.",
        "Warm bread, cold rain, and a quiet hall.",
        "We bought warm bread, cold rain, and a quiet hall, then left.",
        "Alpha stone, gamma field, or epsilon ridge. Warm bread, cold rain, and a quiet hall.",
    ]
    data, _ = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps([{"text": t} for t in texts]), encoding="utf-8")
    runner = """
const E = require(process.argv[1]); const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const c = E.compile(data.markers); const out = [];
const keep = (id) => id === 'rule3' || id === 'rule-stock_frame' || id === 'rule-scene_opener';
for (const j of jobs) {
  const r = E.analyze(j.text, data, c, {mode: 'general', detectors: true});
  out.push(r.matches.filter(m => keep(m.id)).map(m => m.id + ':' + m.start).sort());
}
console.log(JSON.stringify(out));
"""
    out = subprocess.run(
        [NODE, "-e", runner, str(ENGINE), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
        capture_output=True, text=True, check=True, timeout=120)
    got = json.loads(out.stdout)
    for text, js_ids in zip(texts, got, strict=True):
        want = sorted(f"{m.marker_id}:{m.start}" for m in analyze(text).matches
                      if m.marker_id in {"rule3", "rule-stock_frame", "rule-scene_opener"})
        assert js_ids == want, text
