"""The combined verdict matches in Python and in the page's JavaScript."""

import json
import math
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from clichefix import analyze
from clichefix.report.html import render_html
from clichefix.report.terminal import score_line
from clichefix.verdict import (
    BINOCULARS_FLAG_AT,
    binoculars_flagged,
    hand_flagged,
    verdict_for_report,
    verdict_text,
)


def _wilson_percent(wrong: int, total: int, z: float = 1.96) -> tuple[int, int, int]:
    """Nearest percent and a 95% Wilson interval. Matches the clauses in verdict.py."""
    z2 = z * z
    share = wrong / total
    denom = 1 + z2 / total
    centre = (share + z2 / (2 * total)) / denom
    margin = z * math.sqrt(share * (1 - share) / total + z2 / (4 * total * total)) / denom
    low = max(0.0, centre - margin)
    high = min(1.0, centre + margin)
    return round(100 * share), round(100 * low), round(100 * high)


NODE = shutil.which("node")
JS = Path(__file__).resolve().parents[1] / "src" / "clichefix" / "web" / "verdict.js"
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

RUNNER = """
const V = require(process.argv[1]);
const jobs = JSON.parse(process.argv[2]);
const out = jobs.map(j => ({
  text: V.verdictText(j.hand, j.logistic, j.binoculars),
  bino: j.value === null ? null : V.binocularsFlagged(j.value),
}));
console.log(JSON.stringify(out));
"""


def test_python_and_node_print_the_same_verdict():
    jobs = [{"hand": h, "logistic": lo, "binoculars": b, "value": value}
            for h in (False, True) for lo in (False, True)
            for b in (None, False, True)
            for value in (None, 0.71, 0.70, 0.72)]
    raw = subprocess.run([NODE, "-e", RUNNER, str(JS), json.dumps(jobs)],
                         capture_output=True, text=True, check=True, timeout=30)
    got = json.loads(raw.stdout)
    assert "0.71" in JS.read_text(encoding="utf-8")
    for job, row in zip(jobs, got, strict=True):
        assert row["text"] == verdict_text(job["hand"], job["logistic"], job["binoculars"])
        if job["value"] is None:
            assert row["bino"] is None
        else:
            assert row["bino"] is binoculars_flagged(job["value"])
    assert binoculars_flagged(BINOCULARS_FLAG_AT) is True
    assert binoculars_flagged(0.72) is False
    assert hand_flagged(29, "fiction") is True and hand_flagged(28, "fiction") is False
    assert hand_flagged(44, "academic") is True and hand_flagged(43, "academic") is False
    assert hand_flagged(40, "general") is True and hand_flagged(39, "docs") is False
    strong = verdict_text(True, True, True)
    assert strong.startswith("Strong signs of model text")
    assert "0 of 119 humans and 53 of 133 model texts" in strong
    assert "not proof of who wrote it" in strong
    assert verdict_text(True, True, None).startswith("Strong signs of model text")
    assert "58 of 133" in verdict_text(True, True, None)
    assert "Binoculars" in strong
    assert verdict_text(True, False, True).startswith("Likely model text")
    assert verdict_text(True, False, None).startswith("Mixed, look at the highlights")
    assert verdict_text(False, False, False).startswith("No clear signs")
    # Error share: humans on a model-leaning level, model texts on "no clear signs".
    # Nearest percent, 95% Wilson interval with z = 1.96. Same clause in Node via the loop above.
    levels = (
        (True, True, True, 0, 53),
        (True, True, False, 0, 41),
        (True, False, False, 15, 46),
        (False, False, False, 8, 112),
        (True, True, None, 0, 58),
        (True, False, None, 8, 57),
        (False, False, None, 26, 137),
    )
    for hand, logistic, bino, wrong, total in levels:
        line = verdict_text(hand, logistic, bino)
        point, low, high = _wilson_percent(wrong, total)
        clause = f"wrong for about {point}% of texts here (between {low}% and {high}%)"
        assert clause in line
        assert f"{point}% of texts here, {point}%" not in line
        assert "about half and half" in line
        assert "Measured on the texts these scores were tuned on" in line
        assert "on new texts expect more mistakes" in line


def test_reports_show_the_verdict_only_with_logistic_or_binoculars():
    text = "She could hear the rain."
    hand = analyze(text, detectors=False)
    chosen = analyze(text, detectors=False, score="logistic")
    assert verdict_for_report(hand) is None
    assert "On our 252 test texts" not in score_line(hand)
    assert "On our 252 test texts" not in render_html(text, hand)
    assert "On our 252 test texts" in render_html(text, chosen)
    assert "not proof of who wrote it" in verdict_for_report(chosen)
    both = replace(hand, predictability=0.5, predictability_models="observer + performer")
    page = render_html(text, both)
    found = verdict_for_report(both)
    assert "On our 252 test texts" in page and "Binoculars" in page
    assert found is not None and "of the 3 flags" in found
