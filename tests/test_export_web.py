import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from clichefix import analyze
from clichefix.cli import main
from clichefix.export_web import build_data, export

NODE = shutil.which("node")
ENGINE = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "engine.js"
SAMPLE = ("We delve into the rich tapestry of ideas. Moreover, it is **crucial** to leverage a robust approach.\n"
          "```\nrobust leverage\n```\n> We delve here too.\nRobust standard errors are fine here. It's not just a tool, it's a game-changer.\n")

RUNNER = """
const E = require(process.argv[1]); const data = JSON.parse(process.argv[2]);
const text = require('fs').readFileSync(0, 'utf8');
const c = E.compile(data.markers);
const out = {compiled: c.length, modes: {}};
for (const m of Object.keys(data.modes)) { const r = E.analyze(text, data, c, m); out.modes[m] = [r.score, r.matches.length, r.words]; }
console.log(JSON.stringify(out));
"""


def run_js(text):
    data, _ = build_data()
    out = subprocess.run([NODE, "-e", RUNNER, str(ENGINE), json.dumps(data)], input=text, capture_output=True,
                         text=True, check=True, timeout=120)
    return json.loads(out.stdout), len(data["markers"])


def test_page_is_self_contained_and_blocks_network(tmp_path):
    out = tmp_path / "p.html"
    n, skipped = export(out)
    html = out.read_text(encoding="utf-8")
    assert n == 307 and skipped == []
    assert "default-src 'none'" in html and "__DATA__" not in html and "__ENGINE__" not in html
    assert "__SECOND_OPINION__" not in html and "__LOGISTIC__" not in html and "__VERDICT__" not in html
    assert "connect-src http://127.0.0.1:*" in html
    assert 'id="logistic"' in html and "logisticLine(" in html
    assert 'id="verdict"' in html and "verdictText(" in html and "agreementLine(" in html
    for banned in ("XMLHttpRequest", "WebSocket", "sendBeacon", "https://cdn"):
        assert banned not in html
    assert "fetch(" in html  # only the second-opinion helper call below
    for url in re.findall(r'"(https?://[^"]+)"', html):
        assert url.startswith("http://127.0.0.1:"), url
    assert re.search(r"http://(?!127\.0\.0\.1)", html) is None
    assert 'src="' not in html and "<link" not in html  # no external files


def test_cli_export_web(tmp_path, capsys):
    assert main(["export-web", str(tmp_path / "x.html")]) == 0
    assert "markers" in capsys.readouterr().out and (tmp_path / "x.html").exists()


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_js_engine_matches_python_on_a_sample_in_every_mode():
    js, _ = run_js(SAMPLE)
    for mode, (score, hits, words) in js["modes"].items():
        r = analyze(SAMPLE, mode=mode, detectors=False)
        assert (r.score, len(r.matches), r.words) == (score, hits, words), mode


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_every_exported_pattern_compiles_in_javascript():
    js, total = run_js("hello")
    assert js["compiled"] == total
