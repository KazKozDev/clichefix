"""Local helper for the web page's "Second opinion (Binoculars)" panel.

Runs on 127.0.0.1 only with a random token; started by start-clichefix.sh,
which passes the token and port to the page in the URL fragment and kills
this process when it exits. Endpoints (every one needs an Authorization: Bearer <token> header):

  GET  /status     models present, sizes, download progress
  POST /download   download the two Binoculars models into the HF cache
  POST /binoculars {plain text body} -> the same number the CLI prints

No other routes (404), bodies over 200 KB are refused (413), no shell calls.
"""

from __future__ import annotations

import json
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

MAX_BODY = 200 * 1024
DRAIN_CAP = MAX_BODY + 65536  # bounded prefix to swallow on rejects
MODELS = ("Qwen/Qwen3.5-4B-Base", "Qwen/Qwen3.5-0.8B-Base")  # same pair the CLI uses; nothing else is ever fetched


def _install_hint() -> str:
    try:
        from .detectors.predictability import INSTALL_HINT
        return INSTALL_HINT
    except ImportError:
        return "pip install 'clichefix[classifier]' and put the two models in the Hugging Face cache"


def _hf_cache_info() -> dict:
    """Presence and sizes of the two models from the HF cache only (no imports of torch)."""
    try:
        from huggingface_hub import scan_cache_dir
    except ImportError:
        return {"have_hf_hub": False, "models": []}
    try:
        repos = {c.repo_id: c for c in scan_cache_dir().repos}
    except Exception:  # noqa: BLE001  # cache scan can fail for many local reasons
        return {"have_hf_hub": True, "models": []}
    out = []
    for mid in MODELS:
        entry = repos.get(mid)
        files: list[tuple[str, int | None]] = []
        if entry is not None:
            for rev in entry.revisions:
                files.extend((f.file_path.name, f.size_on_disk) for f in rev.files)
        weight = [s for _, s in files if s and s > 1024 * 1024]
        out.append({"id": mid, "present": bool(weight),
                    "bytes": sum(s for _, s in files if s)})
    return {"have_hf_hub": True, "models": out}


_state_lock = threading.Lock()
_download: dict[str, Any] = {"running": False, "done_bytes": 0, "total_bytes": None, "error": None}
_total_cache: dict[str, Any] = {"value": None, "tried": False}


def parent_gone(start_ppid: int) -> bool:
    """True once the process that started this one is gone (reparented away)."""
    import os
    if start_ppid == 1:
        return False
    return os.getppid() != start_ppid


def watch_parent(ppid: int | None = None, interval: float = 5.0, on_gone=None) -> None:
    """Background watchdog: exit when the launching shell is gone, so even kill -9
    of the launcher cannot orphan this server."""
    import os
    import time
    if on_gone is None:
        def on_gone() -> None:
            os._exit(0)
    if ppid is None:
        ppid = os.getppid()
    while not parent_gone(ppid):
        time.sleep(interval)
    on_gone()


def _expected_total() -> int | None:
    """Summed file sizes from the model cards (one network call, cached; None offline)."""
    if _total_cache["tried"]:
        return _total_cache["value"]
    _total_cache["tried"] = True
    try:
        from huggingface_hub import HfApi
        total = 0
        for mid in MODELS:
            for sib in HfApi().model_info(mid).siblings or []:
                size = getattr(sib, "size", None)
                if isinstance(size, int):
                    total += size
        _total_cache["value"] = total or None
    except Exception:  # noqa: BLE001  # offline registry or API shape change: report unknown size
        _total_cache["value"] = None
    return _total_cache["value"]


def models_status() -> dict:
    """What the panel needs: presence, sizes, download progress, readiness."""
    info = _hf_cache_info()
    models = info["models"]
    present = bool(models) and all(m["present"] for m in models)
    with _state_lock:
        snap = dict(_download)
    if snap["total_bytes"]:
        total_bytes: int | None = snap["total_bytes"]
    elif present:
        total_bytes = sum(m["bytes"] for m in models)
    else:
        total_bytes = _expected_total()
    torch_ok, torch_err = True, None
    if present:
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except ImportError as exc:
            torch_ok, torch_err = False, f"{exc.name}: pip install 'clichefix[classifier]'"
    return {"present": present, "models": models, "ready": present and torch_ok,
            "torch_error": torch_err, "downloading": snap["running"],
            "progress": (snap["done_bytes"] / snap["total_bytes"]
                         if snap["total_bytes"] else None),
            "total_bytes": total_bytes, "error": snap["error"],
            "observer": MODELS[0], "performer": MODELS[1]}


def _download_job() -> None:
    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:
        with _state_lock:
            _download["running"] = False
            _download["error"] = "huggingface_hub is missing: " + _install_hint()
        return
    try:
        api = HfApi()
        jobs: list[tuple[str, str, int]] = []
        total = 0
        for mid in MODELS:
            info = api.model_info(mid)
            for sib in info.siblings or []:
                size = getattr(sib, "size", None)
                got = size if isinstance(size, int) else 0
                jobs.append((mid, sib.rfilename, got))
                total += got
        with _state_lock:
            _download["total_bytes"] = total or None
        done = 0
        for mid, name, size in jobs:
            hf_hub_download(mid, name)
            done += size
            with _state_lock:
                _download["done_bytes"] = done
    except Exception as exc:  # noqa: BLE001  # network or disk: report, keep what finished
        with _state_lock:
            _download["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with _state_lock:
            _download["running"] = False


def start_download() -> dict:
    with _state_lock:
        if _download["running"]:
            return {"started": False, "already": True}
        _download.update(running=True, done_bytes=0, total_bytes=None, error=None)
    thread = threading.Thread(target=_download_job, daemon=True)
    thread.start()
    return {"started": True, "already": False}


def score_text(text: str) -> dict:
    try:
        from .detectors import predictability
    except ImportError:
        return {"score": None, "error": _install_hint()}
    try:
        value = predictability.score(text, predictability.DEFAULT_OBSERVER,
                                     predictability.DEFAULT_PERFORMER)
    except predictability.PredictabilityUnavailable as exc:
        return {"score": None, "error": str(exc)}
    return {"score": value, "models": f"{predictability.DEFAULT_OBSERVER} + {predictability.DEFAULT_PERFORMER}"}


class Handler(BaseHTTPRequestHandler):
    server_version = "clichefix-helper/1"

    def log_message(self, *args) -> None:  # quiet
        pass

    def _send(self, code: int, payload: object, origin: str | None) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if getattr(self, "close_connection", False):
            self.send_header("Connection", "close")
        if origin in (None, "null", "file://"):
            self.send_header("Access-Control-Allow-Origin", origin if origin else "*")
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def _bad_host(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
        return host not in ("127.0.0.1", "localhost")

    def _deny(self, origin: str | None) -> bool:
        """True when the request must be refused (replies 403 itself)."""
        if self._bad_host():
            self._send(403, {"error": "bad host"}, origin)
            return True
        if origin not in (None, "null", "file://"):
            self._send(403, {"error": "cross-origin requests are not allowed"}, origin)
            return True
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or not secrets.compare_digest(auth[7:], self.server.token):  # type: ignore[attr-defined]
            self._send(403, {"error": "bad or missing bearer token"}, origin)
            return True
        return False

    def _origin(self) -> str | None:
        return self.headers.get("Origin")

    def do_OPTIONS(self) -> None:
        origin = self._origin()
        if self._bad_host() or (origin is not None and origin not in ("null", "file://")):
            self._send(403, {"error": "cross-origin requests are not allowed"}, origin)
            return
        self.send_response(204)
        if origin in (None, "null", "file://"):
            self.send_header("Access-Control-Allow-Origin", origin if origin else "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self) -> None:
        origin = self._origin()
        if self._bad_host():
            self._send(403, {"error": "bad host"}, origin)
            return
        path = urlparse(self.path).path
        if path == "/status":
            if self._deny(origin):
                return
            self._send(200, models_status(), origin)
        else:
            self._send(404, {"error": "no such route"}, origin)

    def _read_body(self) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return b""
        if length > MAX_BODY:
            # Swallow a bounded prefix so a keep-alive client gets a clean 413
            # instead of a torn connection. Anything bigger just gets cut off.
            remaining = min(length, DRAIN_CAP)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
            if length > DRAIN_CAP:
                self.close_connection = True
            return None
        data = self.rfile.read(length)
        return data if len(data) <= MAX_BODY else None

    def do_POST(self) -> None:
        origin = self._origin()
        if self._bad_host():
            self._send(403, {"error": "bad host"}, origin)
            return
        path = urlparse(self.path).path
        if path == "/download":
            if self._deny(origin):
                return
            if not _hf_cache_info()["have_hf_hub"]:
                self._send(503, {"error": _install_hint()}, origin)
                return
            self._send(200, start_download(), origin)
        elif path == "/binoculars":
            if self._deny(origin):
                return
            raw = self._read_body()
            if raw is None:
                self._send(413, {"error": f"text over the {MAX_BODY // 1024} KB limit"}, origin)
                return
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                self._send(400, {"error": "body is not decodable text"}, origin)
                return
            if not text.strip():
                self._send(400, {"error": "empty text"}, origin)
                return
            result = score_text(text)
            self._send(200 if result["score"] is not None else 503, result, origin)
        else:
            self._send(404, {"error": "no such route"}, origin)


def serve() -> tuple[ThreadingHTTPServer, str]:
    for _ in range(16):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            break
        except OSError:
            continue
    else:  # pragma: no cover - a free loopback port always exists in practice
        raise OSError("no free port on 127.0.0.1")
    host, _ = server.server_address[:2]
    assert host in ("127.0.0.1", "::1"), host
    server.token = secrets.token_urlsafe(32)  # type: ignore[attr-defined]
    return server, server.token  # type: ignore[attr-defined]


def main() -> int:
    server, token = serve()
    port = server.server_address[1]
    print(json.dumps({"port": port, "token": token}), flush=True)
    threading.Thread(target=watch_parent, kwargs={"interval": 5.0}, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
