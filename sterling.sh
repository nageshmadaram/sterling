#!/bin/sh
# One-command Sterling launcher.
# Resolves the project venv Python first; falls back to system python3.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PYTHON="$ROOT/backend/.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON=$(command -v python3)
# One release entrypoint; existing start/up/status/urls commands stay intact.
if [ "${1:-}" = "release" ]; then
  shift
  exec "$PYTHON" "$ROOT/scripts/sterling_release.py" "$@"
fi
exec "$PYTHON" "$ROOT/scripts/sterling_stack.py" "$@"
