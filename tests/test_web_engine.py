"""The page's JavaScript engine gives the same answers as the Python package: detectors, modes, eras, filters,
fixes, anti-prompt, commit messages, source comments. Skipped when node is not installed."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze, antiprompt, comments, commitmsg, fixer
from clichefix.eras import resolve_era
from clichefix.export_web import build_data
from clichefix.modes import detect_mode

NODE = shutil.which("node")
ENGINE = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "engine.js"
FIX = Path(__file__).parent / "fixtures"
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const E = require(process.argv[1]); const fs = require('fs');
const data = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')); const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const c = E.compile(data.markers); const out = [];
for (const j of jobs) {
  if (j.fn === 'analyze') { const r = E.analyze(j.text, data, c, j.opts);
    out.push({score: r.score, hits: r.matches.length, words: r.words, mode: r.mode, signals: r.signals.map(s => s.id).sort(), ids: r.matches.map(m => m.id + ':' + m.start).sort()}); }
  else if (j.fn === 'fixSafe') out.push(E.fixSafe(j.text));
  else if (j.fn === 'fixWords') { const r = E.analyze(j.text, data, c, {mode: 'general', detectors: false}); out.push(E.fixWords(j.text, r.matches, data.swaps)); }
  else if (j.fn === 'antiPrompt') out.push(E.antiPrompt(E.analyze(j.text, data, c, j.opts)));
  else if (j.fn === 'commitMask') out.push(E.commitMask(j.text));
  else if (j.fn === 'extractComments') out.push(E.extractComments(j.text, j.ext));
  else if (j.fn === 'detectMode') out.push(E.detectMode(j.text, j.filename));
  else if (j.fn === 'resolveEra') out.push(E.resolveEra(j.text));
}
console.log(JSON.stringify(out));
"""


def js(jobs, tmp_path):
    data, _ = build_data()
    (tmp_path / "d.json").write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "j.json").write_text(json.dumps(jobs), encoding="utf-8")
    out = subprocess.run([NODE, "-e", RUNNER, str(ENGINE), str(tmp_path / "d.json"), str(tmp_path / "j.json")],
                         capture_output=True, text=True, check=True, timeout=300)
    return json.loads(out.stdout)


def u16(text, cp):
    return len(text[:cp].encode("utf-16-le")) // 2


LLM = (FIX / "llm_essay.txt").read_text(encoding="utf-8")
HUMAN = (FIX / "human_essay.txt").read_text(encoding="utf-8")
MD = ("# Getting Started\n\n## Why It Matters\n\nWe delve into the rich tapestry of options — it is **crucial** to leverage a "
      "robust approach. Not just fast, but reliable. Why does it work? Because the cache is warm.\n\n- Streamlining workflows\n"
      "- Enhancing quality\n- Boosting trust\n\n```\nrobust\n```\n> We delve here too.\n\n## Conclusion\n\nOverall, this shows "
      "that it is all about balance. 🚀 ✅ Done.\n") * 3
SAMPLES = {"llm": LLM, "human": HUMAN, "md": MD}
OPTIONS = [{"mode": m} for m in ("general", "academic", "business", "fiction", "social", "docs", "auto")] + [
    {"mode": "general", "era": "gpt5"}, {"mode": "general", "era": "2024-09"}, {"mode": "general", "disable": ["lexical", "str-triads"]},
    {"mode": "general", "allow": ["moreover", "in conclusion"]}, {"mode": "general", "categories": ["lexical", "phrasal"]},
    {"mode": "general", "minWeight": 2}, {"mode": "general", "skipQuotes": "all"}, {"mode": "general", "skipQuotes": "none"},
    {"mode": "docs", "detectors": False}]


def py_analyze(text, o):
    return analyze(text, mode=o.get("mode", "general"), detectors=o.get("detectors", True), era=o.get("era"),
                   disable=o.get("disable", ()), allow=o.get("allow", ()), categories=o.get("categories"),
                   min_weight=o.get("minWeight", 0), skip_quotes=o.get("skipQuotes", "block"))


def test_analyze_with_whole_text_detectors_and_every_option(tmp_path):
    jobs = [{"fn": "analyze", "text": t, "opts": o} for t in SAMPLES.values() for o in OPTIONS]
    res = js(jobs, tmp_path)
    for job, got in zip(jobs, res, strict=True):
        r = py_analyze(job["text"], job["opts"])
        want = {"score": r.score, "hits": len(r.matches), "words": r.words, "mode": r.mode,
                "signals": sorted(s.id for s in r.signals),
                "ids": sorted(f"{m.marker_id}:{u16(job['text'], m.start)}" for m in r.matches)}
        assert got == want, job["opts"]


def test_safe_fixes_and_word_swaps(tmp_path):
    dirty = ("Zero\u200bwidth, a\u00a0no-break, soft\u00adhyphen\ufeff, link https://x.com/a?utm_source=chatgpt.com&id=3 and "
             "`code\u200b` kept.\n```\nblock\u00a0kept\n```\nAn intricate plan. Moreover, it is crucial to leverage the tapestry. "
             "Elevate Pro is a name. See highest-leverage and moreover.com.")
    jobs = [{"fn": "fixSafe", "text": dirty}, {"fn": "fixWords", "text": dirty}, {"fn": "fixWords", "text": LLM}]
    res = js(jobs, tmp_path)
    fixed = fixer.fix(dirty)
    assert res[0] == {"text": fixed.text, "changes": fixed.changes}
    for got, text in ((res[1], dirty), (res[2], LLM)):
        want = fixer.fix_words(text, analyze(text, detectors=False).matches)
        assert (got["text"], got["changes"]) == (want.text, want.changes)


def test_anti_prompt_commit_mask_mode_and_era(tmp_path):
    msgs = ["Add the thing\n\nIt is crucial to leverage it.\n\nCo-Authored-By: A <a@b.c>\n", "Merge branch 'x' into main\n",
            "Fix bug\n# comment line\n\nbody text here\n# ------------------------ >8 ------------------------\ndiff --git",
            "Only title\n\nFixes #12\n"]
    jobs = ([{"fn": "antiPrompt", "text": t, "opts": {"mode": "general", "detectors": True}} for t in (LLM, MD, HUMAN)]
            + [{"fn": "commitMask", "text": m} for m in msgs]
            + [{"fn": "detectMode", "text": t, "filename": "a.md"} for t in (LLM, MD, "Dear Anna,\n\nPlease find the invoice attached.\n\nBest regards,\nTom\n", "@bob #fun yay! wow! cool!", '"Go," she said. He asked why.')]
            + [{"fn": "resolveEra", "text": e} for e in ("gpt4", "2023-02", "2024-09", "2026-12", "2022-05")])
    res = js(jobs, tmp_path)
    ap = [antiprompt.build(analyze(t, mode="general", detectors=True)) for t in (LLM, MD, HUMAN)]
    assert res[:3] == ap
    assert res[3:7] == [commitmsg.mask(m) for m in msgs]
    modes = [detect_mode(t, "a.md") for t in (LLM, MD, "Dear Anna,\n\nPlease find the invoice attached.\n\nBest regards,\nTom\n", "@bob #fun yay! wow! cool!", '"Go," she said. He asked why.')]
    assert res[7:12] == modes
    assert res[12:] == [resolve_era(e) for e in ("gpt4", "2023-02", "2024-09", "2026-12", "2022-05")]


PY_SRC = '''"""Leverage robust caching to streamline the ever-evolving build pipeline."""
# Copyright 2020 Someone. Licensed under MIT; we delve into everything here.

import os  # noqa
URL = "http://example.com/delve-into-tapestry"  # It is important to note that this seamlessly works


def f():
    """Unlocks the full potential of our rich tapestry of cache keys."""
    delve = "delve"  # plain note
    return delve
'''
JS_SRC = '''/* Copyright 2024 Foo. Licensed under MIT. We delve. */
// We delve into the rich tapestry here
const s = "delve into this // not a comment"; /* seamless
 * robust landscape */
const t = `leverage // no`; // fine
'''


def test_source_comments(tmp_path):
    res = js([{"fn": "extractComments", "text": PY_SRC, "ext": "py"}, {"fn": "extractComments", "text": JS_SRC, "ext": "js"},
              {"fn": "extractComments", "text": "plain", "ext": "txt"}], tmp_path)
    assert res[1] == comments.extract(JS_SRC, ".js")  # same scanner as the command line
    assert res[2] == "plain"
    assert len(res[0]) == len(PY_SRC) and res[0].count("\n") == PY_SRC.count("\n")
    for kept in ("Leverage robust caching", "It is important to note", "Unlocks the full potential", "plain note"):
        assert kept in res[0]
    for gone in ("delve into everything", "delve-into-tapestry", 'delve = "delve"', "noqa"):
        assert gone not in res[0]
