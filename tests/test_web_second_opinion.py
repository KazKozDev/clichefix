"""The local Binoculars helper and the page script around it.

Helper: binds 127.0.0.1 only, every route needs a Bearer token, unknown routes
are 404, oversize bodies are 413, /binoculars returns what the CLI code
computes on a stub model (never loads real models here), the token file is
mode 600 and the helper dies with the launcher. Page script: pure helpers
under node.
"""

import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from clichefix import web_helper

NODE = shutil.which("node")
SO_JS = Path(__file__).parent.parent / "src" / "clichefix" / "web" / "second_opinion.js"
LAUNCHER = Path(__file__).parent.parent / "start-clichefix.sh"
ROOT = Path(__file__).parent.parent

RUNNER = """
const S = require(process.argv[1]); const out = {};
out.frag_ok = S.parseHelperFragment("#so=tok123&port=8123");
out.frag_bad = [S.parseHelperFragment(""), S.parseHelperFragment("#so=x"), S.parseHelperFragment("#so=t&port=99999"), S.parseHelperFragment("#nope=1&port=2")];
out.urls = [S.statusUrl(8123), S.binocularsUrl(8123), S.downloadUrl(1), S.authHeader("tok")];
out.states = [
  S.panelState({helper: false}),
  S.panelState({helper: true, up: false}),
  S.panelState({helper: true, up: true, downloading: true, progress: 0.5}),
  S.panelState({helper: true, up: true, downloading: false, present: false}),
  S.panelState({helper: true, up: true, downloading: false, present: true})];
out.meaning = S.meaningFor(1.234);
out.gb = [S.gb(10737418240), S.gb(null)];
out.verdict = [S.verdictText(100, 99), S.verdictText(100, 100)];
console.log(JSON.stringify(out));
"""


def serve():
    server, token = web_helper.serve()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, token


def call(server, token, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
    heads = dict(headers or {})
    if token is not None:
        heads["Authorization"] = "Bearer " + token
    if body is not None and not isinstance(body, (bytes, str)):
        raise AssertionError("body must be bytes or str")
    data = body.encode() if isinstance(body, str) else body
    if data is not None:
        heads["Content-Type"] = "text/plain"
    conn.request(method, path, body=data, headers=heads)
    resp = conn.getresponse()
    return resp.status, resp.read(), dict(resp.getheaders())


def test_binds_loopback_only_and_needs_bearer_token():
    server, token = serve()
    try:
        assert server.server_address[0] == "127.0.0.1"
        assert call(server, None, "GET", "/status")[0] == 403
        assert call(server, "wrong", "GET", "/status")[0] == 403
        assert call(server, token + "x", "GET", "/status")[0] == 403
        assert call(server, token, "GET", "/nope")[0] == 404
        assert call(server, token, "POST", "/nope", "")[0] == 404
    finally:
        server.shutdown()


def test_query_string_token_is_not_accepted():
    server, token = serve()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        conn.request("GET", "/status?token=" + token)
        assert conn.getresponse().status == 403
    finally:
        server.shutdown()


def test_cross_origin_preflight_allows_authorization_header():
    server, _token = serve()
    try:
        preflight = {"Origin": "null", "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "authorization, content-type"}
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        conn.request("OPTIONS", "/binoculars", headers=preflight)
        resp = conn.getresponse()
        assert resp.status == 204
        allow = resp.getheader("Access-Control-Allow-Headers", "")
        assert "authorization" in allow.lower()
        assert "content-type" in allow.lower()
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        conn.request("OPTIONS", "/status", headers={"Origin": "http://evil.example",
                                                         "Access-Control-Request-Method": "GET"})
        assert conn.getresponse().status == 403
    finally:
        server.shutdown()


def test_foreign_host_and_origin_are_rejected():
    server, token = serve()
    try:
        assert call(server, token, "GET", "/status", headers={"Host": "evil.example:1"})[0] == 403
        assert call(server, token, "POST", "/binoculars", "hi", {"Host": "attacker.test"})[0] == 403
        code, _, _headers = call(server, token, "OPTIONS", "/status", headers={"Origin": "http://evil.example"})
        assert code == 403
        code, _, _ = call(server, token, "OPTIONS", "/status")
        assert code == 204
        code, _, _ = call(server, token, "OPTIONS", "/status", headers={"Origin": "null"})
        assert code == 204
    finally:
        server.shutdown()


def test_status_shape_and_download_without_hf_hub():
    server, token = serve()
    try:
        code, raw, _ = call(server, token, "GET", "/status")
        assert code == 200
        status = json.loads(raw)
        for key in ("present", "models", "ready", "downloading", "progress",
                    "total_bytes", "observer", "performer"):
            assert key in status, key
        assert status["observer"].endswith("Qwen3.5-4B-Base")
        code, raw, _ = call(server, token, "POST", "/download", "")
        assert code in (200, 503)  # 503 here: no huggingface_hub in this venv
        assert call(server, None, "POST", "/download", "")[0] == 403
    finally:
        server.shutdown()


def test_binoculars_rejects_big_and_bad_bytes_and_uses_library_number(monkeypatch):
    server, token = serve()
    try:
        seen = {}

        def stub(text):
            seen["text"] = text
            return {"score": 1.25, "models": "O + P"}

        monkeypatch.setattr(web_helper, "score_text", stub)
        code, _, _ = call(server, token, "POST", "/binoculars", "x" * (web_helper.MAX_BODY + 8))
        assert code == 413
        # The rejected body is swallowed, so the same keep-alive connection stays usable.
        conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
        conn.request("POST", "/binoculars", body="x" * (web_helper.MAX_BODY + 8),
                     headers={"Content-Type": "text/plain", "Authorization": "Bearer " + token})
        assert conn.getresponse().status == 413
        conn.request("GET", "/status", headers={"Authorization": "Bearer " + token})
        resp = conn.getresponse()
        assert resp.status == 200 and "present" in json.loads(resp.read())
        assert call(server, token, "POST", "/binoculars", "   ")[0] == 400
        assert call(server, token, "POST", "/binoculars", b"\xff\xfe binary \x80")[0] == 400
        assert call(server, None, "POST", "/binoculars", "hi")[0] == 403
        code, raw, _ = call(server, token, "POST", "/binoculars", "hello world")
        assert code == 200
        assert json.loads(raw)["score"] == 1.25
        assert seen["text"] == "hello world"
    finally:
        server.shutdown()


def test_watch_parent_fires_once_the_parent_is_gone():
    calls = []
    assert web_helper.parent_gone(os.getppid() + 10**10) is True
    assert web_helper.parent_gone(os.getppid()) is False
    assert web_helper.parent_gone(1) is False
    web_helper.watch_parent(os.getpid() + 10**6, interval=0.01, on_gone=lambda: calls.append(1))
    assert calls == [1]


def test_launcher_helper_json_is_mode_600(tmp_path):
    env = dict(os.environ, APP=str(tmp_path), CLICHEFIX_PYTHON=sys.executable, CLICHEFIX_NO_OPEN="1")
    script = ('source "$LAUNCHER"; ROOT="$REPOROOT"; APP="$APP"; '
              "start_helper; rc=$?; echo RC=$rc; echo FRAG=$FRAG; echo JSON=$HELPER_JSON; exit $rc")
    proc = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False, env={
        **env, "LAUNCHER": str(LAUNCHER), "REPOROOT": str(ROOT), "APP": str(tmp_path)}, timeout=120)
    assert proc.returncode == 0, proc.stderr
    frag = next(l.split("FRAG=", 1)[1] for l in proc.stdout.splitlines() if l.startswith("FRAG="))
    assert frag.startswith("#so=") and "&port=" in frag
    helper_json = next(l.split("JSON=", 1)[1] for l in proc.stdout.splitlines() if l.startswith("JSON="))
    assert oct(os.stat(helper_json).st_mode & 0o777) == "0o600"
    payload = json.loads(Path(helper_json).read_text(encoding="utf-8"))
    assert payload["token"] and isinstance(payload["port"], int)


LIVE_FETCH = """
const [port, token] = [process.env.HELPER_PORT, process.env.HELPER_TOKEN];
const base = "http://127.0.0.1:" + port;
const auth = { "Authorization": "Bearer " + token };
const out = {};
(async () => {
  let r = await fetch(base + "/status", { headers: auth });
  out.status = [r.status, (await r.json()).observer];
  r = await fetch(base + "/status");
  out.no_auth = r.status;
  r = await fetch(base + "/nope", { headers: auth });
  out.no_route = r.status;
  r = await fetch(base + "/binoculars", { method: "POST", headers: { ...auth, "Content-Type": "text/plain" }, body: "hello world".repeat(20) });
  out.binoculars = [r.status, (await r.json()).error || null];
  console.log(JSON.stringify(out));
})().catch(e => { console.log(JSON.stringify({ fatal: String(e && e.message || e) })); process.exit(1); });
"""


def test_browser_like_fetch_with_page_headers():
    if not NODE:
        pytest.skip("node is not installed")
    server, token = serve()
    try:
        env = {**os.environ, "HELPER_PORT": str(server.server_address[1]), "HELPER_TOKEN": token}
        proc = subprocess.run([NODE, "-e", LIVE_FETCH], capture_output=True, text=True, check=False,
                              env=env, timeout=120)
        assert proc.returncode == 0, proc.stderr[-2000:]
        got = json.loads(proc.stdout)
        assert got["status"][0] == 200, got
        assert got["status"][1].endswith("Qwen3.5-4B-Base")
        assert got["no_auth"] == 403
        assert got["no_route"] == 404
        # no torch/models here, so the helper must refuse with JSON, not a crash
        assert got["binoculars"][0] == 503
        assert isinstance(got["binoculars"][1], str)
    finally:
        server.shutdown()


def test_js_pure_helpers():
    if not NODE:
        pytest.skip("node is not installed")
    out = subprocess.run([NODE, "-e", RUNNER, str(SO_JS)], capture_output=True, text=True, check=True, timeout=120)
    got = json.loads(out.stdout)
    assert got["frag_ok"] == {"token": "tok123", "port": 8123}
    assert got["frag_bad"] == [None, None, None, None]
    assert got["urls"] == ["http://127.0.0.1:8123/status",
                           "http://127.0.0.1:8123/binoculars",
                           "http://127.0.0.1:1/download",
                           {"Authorization": "Bearer tok"}]
    assert got["states"] == ["off", "no-helper", "downloading", "no-models", "ready"]
    assert got["meaning"] == "Binoculars 1.23 — lower means more predictable, more model-like; not part of the score."
    assert got["gb"] == ["10.0", None]
    assert got["verdict"] == ["Under 100 words: the number would be too noisy, skipped.", ""]
