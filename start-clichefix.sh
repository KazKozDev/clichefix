#!/usr/bin/env bash
# One-click start for the clichefix web page: paste a text, see the clichés. Nothing is uploaded.
# Needs Python 3.11+ (or none at all: then it opens the ready-made clichefix.html next to this file).
# It installs the one missing dependency (PyYAML) into its own folder, never into your system Python.
# Environment: CLICHEFIX_PYTHON=<python to use>, CLICHEFIX_HOME=<work folder>, CLICHEFIX_NO_OPEN=1 (do not open a browser).
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="${CLICHEFIX_HOME:-$HOME/.clichefix-app}"
OUT="$APP/clichefix.html"
READY="$ROOT/clichefix.html"
mkdir -p "$APP"

say() { printf '%s\n' "$*"; }

open_page() {
  if [ "${CLICHEFIX_NO_OPEN:-}" = 1 ]; then say "Page: $1"; return 0; fi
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

if PYTHONPATH="$ROOT/src" "$PY" -m clichefix export-web "$OUT" >/dev/null 2>&1; then
  say "Opening $OUT"
  open_page "$OUT"
else
  use_ready_page "Could not build the page."
fi
