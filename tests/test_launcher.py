"""The one-click launchers (start-clichefix.*) and the ready-made web page they fall back on."""

import os
import shutil
import subprocess
import sys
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


@pytest.mark.skipif(bash is None, reason="needs bash")
def test_launchers_are_executable_and_parse():
    for name in ("start-clichefix.sh", "start-clichefix.command"):
        assert os.access(ROOT / name, os.X_OK), f"{name} is not executable"
        assert subprocess.run([bash, "-n", str(ROOT / name)], check=False).returncode == 0
