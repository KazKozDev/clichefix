#!/usr/bin/env bash
# One-click start for the clichefix web page: paste a text, see the clichés. Nothing is uploaded.
# Needs Python 3.11+ (or none at all: then it opens the ready-made clichefix.html next to this file).
# It installs the one missing dependency (PyYAML) into its own folder, never into your system Python.
# Environment: CLICHEFIX_PYTHON=<python to use>, CLICHEFIX_HOME=<work folder>, CLICHEFIX_NO_OPEN=1 (do not open a browser), CLICHEFIX_OPEN_CMD="<browser command>" (open with this instead of open/xdg-open).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="${CLICHEFIX_HOME:-$HOME/.clichefix-app}"
OUT="$APP/clichefix.html"
READY="$ROOT/clichefix.html"
mkdir -p "$APP"

say() { printf '%s\n' "$*"; }

open_page() {
  if [ "${CLICHEFIX_NO_OPEN:-}" = 1 ]; then say "Page: $1"; return 0; fi
  if [ -n "${CLICHEFIX_OPEN_CMD:-}" ]; then $CLICHEFIX_OPEN_CMD "$1"; return $?; fi
  if command -v open >/dev/null 2>&1; then open "$1"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$1" >/dev/null 2>&1
  else say "Open this file in your browser: $1"; fi
}

use_ready_page() {
  if [ -f "$READY" ]; then
    say "$1 Opening the ready-made page instead."
    open_page "$READY"; exit 0
  fi
  say "$1"; exit 1
}

find_python() {
  local c
  for c in "${CLICHEFIX_PYTHON:-}" python3.13 python3.12 python3.11 python3 python; do
    [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 || continue
    if "$c" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then command -v "$c"; return 0; fi
  done
  return 1
}

PY="$(find_python)" || use_ready_page "Python 3.11 or newer was not found (get it at https://www.python.org/downloads/)."

if ! "$PY" -c 'import yaml' 2>/dev/null; then
  VPY="$APP/venv/bin/python"
  if ! "$VPY" -c 'import yaml' 2>/dev/null; then
    say "First start: installing the one dependency (PyYAML) into $APP/venv ..."
    "$PY" -m venv "$APP/venv" >/dev/null 2>&1 && "$VPY" -m pip install --quiet --disable-pip-version-check PyYAML \
      || use_ready_page "Could not install PyYAML (no internet?)."
  fi
  PY="$VPY"
fi

# Starts the local second-opinion helper. Sets HELPER_JSON, HELPER_PID and FRAG
# (the #so=...&port=... URL fragment). The token file is created mode 600
# before the helper writes to it. Returns 0 when the helper answered.
start_helper() {
  HELPER_JSON="$APP/helper.json"
  HELPER_PID=""
  FRAG=""
  rm -f "$HELPER_JSON"
  ( umask 077; : > "$HELPER_JSON" )
  PYTHONPATH="$ROOT/src" nohup "$PY" -m clichefix.web_helper >"$HELPER_JSON" 2>"$APP/helper.log" &
  HELPER_PID=$!
  trap 'rm -f "$APP/open.html"; kill $HELPER_PID 2>/dev/null' EXIT INT TERM HUP
  local i
  for i in $(seq 1 50); do
    [ -s "$HELPER_JSON" ] && break
    kill -0 $HELPER_PID 2>/dev/null || break
    sleep 0.1
  done
  if [ ! -s "$HELPER_JSON" ]; then kill $HELPER_PID 2>/dev/null; return 1; fi
  chmod 600 "$HELPER_JSON"
  FRAG=$(PYTHONPATH="$ROOT/src" "$PY" -c 'import json,sys; d=json.load(open(sys.argv[1])); print("#so=" + d["token"] + "&port=" + str(d["port"]))' "$HELPER_JSON" 2>/dev/null) || return 1
  [ -n "$FRAG" ] || return 1
  return 0
}

open_with_helper() {
  local PAGE="$APP/open.html"
  rm -f "$PAGE"
  ( umask 077; : > "$PAGE" )
  cat > "$PAGE" <<EOF
<!doctype html>
<html><head><meta charset="utf-8"><title>clichefix</title></head>
<body><script>location.replace('clichefix.html' + '$FRAG');</script></body>
</html>
EOF
  chmod 600 "$PAGE"
  open_page "$PAGE"
  say "Second-opinion helper running (close this window to stop it)."
  wait $HELPER_PID 2>/dev/null
}

main() {
if PYTHONPATH="$ROOT/src" "$PY" -m clichefix export-web "$OUT" >/dev/null 2>&1; then
  say "Opening $OUT"
  if [ "${CLICHEFIX_NO_OPEN:-0}" = 1 ]; then open_page "$OUT"; return 0; fi
  if start_helper; then
    open_with_helper
  else
    open_page "$OUT"
  fi
else
  use_ready_page "Could not build the page."
fi
}

if [ "${BASH_SOURCE[0]:-}" = "$0" ]; then
  main "$@"
fi
