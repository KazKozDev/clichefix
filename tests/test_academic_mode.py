"""Academic mode: the measured detector, cut 44, and structural fix 1+2+3."""

import json

from clichefix import analyze, load_config
from clichefix.cli import main
from clichefix.modes import cue_counts, detect_mode, load_modes, points
from clichefix.scoring import label_for

PAPER = "See (Thompson et al., 2004) and also [12]."
WALK = "The dog walked home. We talked about dinner."
DOCS = """# Getting started

```
$ thing --help
```

| flag | meaning |
|---|---|
| `-v` | verbose |
"""


def test_citations_cross_the_measured_threshold_and_a_walk_does_not():
    assert detect_mode(PAPER) == "academic"
    assert detect_mode(WALK) == "general"
    assert points(cue_counts(PAPER)) >= 6
    assert points(cue_counts(WALK)) < 6


def test_one_companion_does_not_stack_and_needs_the_latinate_floor():
    bare = {"citation": 0, "number": 0, "latinate": 10, "we": 0, "section": 1, "hedge": 0}
    stacked = {**bare, "hedge": 2, "we": 1, "number": 1}
    shy = {**bare, "latinate": 9.9, "hedge": 2}
    assert points(bare) == points(stacked) == 6
    assert points(shy) < 6


def test_academic_cues_outrank_a_docs_surface():
    assert detect_mode(DOCS + "\n" + PAPER) == "academic"
    assert detect_mode(DOCS) == "docs"


def test_explicit_academic_mode_and_config(tmp_path, capsys):
    path = tmp_path / ".clichefix.toml"
    path.write_text('mode = "academic"\n')
    assert load_config(path).mode == "academic"
    text = tmp_path / "t.txt"
    text.write_text("Hello there.")
    assert main(["check", str(text), "--no-config", "--mode", "academic", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "academic"
    assert analyze("Hello there.", mode="academic").mode == "academic"


def test_academic_cut_is_44_and_the_other_cuts_stay():
    assert label_for(40, "academic") == "light"
    assert label_for(43, "academic") == "light"
    assert label_for(44, "academic") == "noticeable"
    assert label_for(40, "general") == "noticeable"
    assert label_for(29, "fiction") == "noticeable"
    assert label_for(28, "fiction") == "light"
    assert label_for(39, "docs") == "light"


def test_academic_settings_live_with_the_modes_and_match_general_weights():
    modes = load_modes()
    academic = modes["academic"]
    for key, value in modes["general"].items():
        assert academic[key] == value
    assert academic["cut"] == 44
    assert academic["participial_min"] == 10
    assert academic["richness_min"] == 0.735
    assert academic["drop"] == "phr-plays-a-role"


def _letters(i: int) -> str:
    chars = []
    n = i + 1
    while n:
        n, rest = divmod(n - 1, 26)
        chars.append(chr(ord("a") + rest))
    return "".join(reversed(chars))


def test_participial_under_10_per_1000_counts_only_outside_academic_mode():
    # 2 comma-led participles in 250 words is 8 per 1,000: the weight-1 band.
    text = "na " * 242 + ", ensuring the point stands" * 2
    general = analyze(text, mode="general")
    academic = analyze(text, mode="academic")
    assert any(s.id == "syn-participial-clauses" for s in general.signals)
    assert all(s.id != "syn-participial-clauses" for s in academic.signals)
    assert academic.score < general.score


def test_participial_from_10_per_1000_still_counts_in_academic_mode():
    # 2 participles in 200 words is 10 per 1,000: the weight-2 band, kept.
    text = "na " * 192 + ", ensuring the point stands" * 2
    academic = analyze(text, mode="academic")
    assert any(s.id == "syn-participial-clauses" and s.value >= 10 for s in academic.signals)


def test_rich_vocabulary_under_0_735_counts_only_outside_academic_mode():
    # 73 letter-only types in every 100-word window: MATTR 0.73, the weight-1 band.
    vocab = [_letters(i) for i in range(73)]
    block = vocab + vocab[:27]
    text = " ".join(block * 2)
    general = analyze(text, mode="general")
    academic = analyze(text, mode="academic")
    assert any(s.id == "div-rich-vocabulary" and s.value < 0.735 for s in general.signals)
    assert all(s.id != "div-rich-vocabulary" for s in academic.signals)


def test_plays_a_role_does_not_count_in_academic_mode():
    text = "The enzyme plays a pivotal role in this pathway."
    general = analyze(text, mode="general", detectors=False)
    academic = analyze(text, mode="academic", detectors=False)
    assert any(m.marker_id == "phr-plays-a-role" for m in general.matches)
    assert all(m.marker_id != "phr-plays-a-role" for m in academic.matches)
    assert academic.score < general.score


def _web_report(text, mode, tmp_path):
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        return None
    from clichefix.export_web import build_data

    engine = Path(__file__).resolve().parents[1] / "src" / "clichefix" / "web" / "engine.js"
    data, _skipped = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "t.txt").write_text(text, encoding="utf-8")
    script = (
        "const E=require(process.argv[1]); const fs=require('fs');"
        "const data=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));"
        "const text=fs.readFileSync(process.argv[3],'utf8');"
        "const mode=process.argv[4]; const c=E.compile(data.markers);"
        "const detected=E.detectMode(text);"
        "const r=E.analyze(text, data, c, {mode, detectors:true});"
        "console.log(JSON.stringify({detected, mode:r.mode, score:r.score, label:r.label,"
        "signals:r.signals.map(s=>s.id), ids:r.matches.map(m=>m.id)}));"
    )
    out = subprocess.run([node, "-e", script, str(engine), str(tmp_path / "d.json"),
                          str(tmp_path / "t.txt"), mode], capture_output=True, text=True, check=True, timeout=60)
    return json.loads(out.stdout)


def test_web_engine_matches_academic_detection_and_the_three_drops(tmp_path):
    import shutil

    if not shutil.which("node"):
        return
    low = "na " * 242 + ", ensuring the point stands" * 2
    rich_vocab = [_letters(i) for i in range(73)]
    rich = " ".join((rich_vocab + rich_vocab[:27]) * 2)
    plays = "The enzyme plays a pivotal role in this pathway."
    for text, mode in ((PAPER, "auto"), (WALK, "auto"), (low, "academic"), (low, "general"),
                       (rich, "academic"), (rich, "general"), (plays, "academic"), (plays, "general")):
        got = _web_report(text, mode, tmp_path)
        report = analyze(text, mode=mode)
        assert got["detected"] == detect_mode(text)
        assert got["mode"] == report.mode
        assert got["score"] == report.score
        assert got["label"] == report.label
        assert sorted(got["signals"]) == sorted(s.id for s in report.signals)
        assert sorted(got["ids"]) == sorted(m.marker_id for m in report.matches)
