"""The one-click launchers (start-clichefix.*) and the ready-made web page they fall back on."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from clichefix.export_web import export

ROOT = Path(__file__).resolve().parents[1]
bash = shutil.which("bash")


def test_ready_made_page_is_current(tmp_path):
    """clichefix.html is committed for people without Python; regenerate it with `clichefix export-web` after dictionary changes."""
    fresh = tmp_path / "page.html"
    export(fresh)
    assert (ROOT / "clichefix.html").read_bytes() == fresh.read_bytes()


@pytest.mark.skipif(bash is None, reason="needs bash")
def test_shell_launcher_builds_the_page_without_opening_a_browser(tmp_path):
    env = {**os.environ, "CLICHEFIX_NO_OPEN": "1", "CLICHEFIX_HOME": str(tmp_path), "CLICHEFIX_PYTHON": sys.executable}
    done = subprocess.run([bash, str(ROOT / "start-clichefix.sh")], env=env, capture_output=True, text=True,
                          timeout=120, check=False)
    assert done.returncode == 0, done.stderr
    page = tmp_path / "clichefix.html"
    assert page.is_file() and "<textarea" in page.read_text(encoding="utf-8")
    assert not (tmp_path / "open.html").exists()
    assert not (tmp_path / "helper.json").exists()


@pytest.mark.skipif(bash is None, reason="needs bash")
def test_open_html_launcher_page_created_with_fragment_and_cleaned_up(tmp_path):
    rec = tmp_path / "opened.txt"
    opener = tmp_path / "opener.sh"
    opener.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$RECORDER_OUT"\n')
    opener.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "CLICHEFIX_HOME": str(home), "CLICHEFIX_PYTHON": sys.executable,
           "CLICHEFIX_OPEN_CMD": str(opener), "RECORDER_OUT": str(rec)}
    proc = subprocess.Popen([bash, str(ROOT / "start-clichefix.sh")], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        page = home / "open.html"
        deadline = time.monotonic() + 100
        while not page.exists():
            assert proc.poll() is None, "launcher exited before writing open.html"
            assert time.monotonic() < deadline, "timed out waiting for open.html"
            time.sleep(0.5)
        helper_json = home / "helper.json"
        payload = json.loads(helper_json.read_text(encoding="utf-8"))
        assert oct(page.stat().st_mode & 0o777) == "0o600"
        text = page.read_text(encoding="utf-8")
        assert "location.replace('clichefix.html' + '#so=" in text
        assert payload["token"] in text
        assert f"&port={payload['port']}" in text
        deadline = time.monotonic() + 30
        opened = []
        while not opened:
            assert time.monotonic() < deadline, "browser open command was not called"
            opened = rec.read_text(encoding="utf-8").split() if rec.exists() else []
            time.sleep(0.5)
        assert opened == [str(page)]
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    assert not page.exists()
    port = payload["port"]
    deadline = time.monotonic() + 15
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
        except OSError:
            break
        assert time.monotonic() < deadline, "helper still listening after launcher exit"
        time.sleep(0.5)


@pytest.mark.skipif(bash is None, reason="needs bash")
def test_launchers_are_executable_and_parse():
    for name in ("start-clichefix.sh", "start-clichefix.command"):
        assert os.access(ROOT / name, os.X_OK), f"{name} is not executable"
        assert subprocess.run([bash, "-n", str(ROOT / name)], check=False).returncode == 0
