#!/usr/bin/env bash
# Read-only observer, separate from the original daily capture.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
: "${STERLING_UNIFIED_SOURCE_ROOT:?Pinned source required}"
: "${STERLING_UNIFIED_PYTHON:?Installed interpreter required}"
PIN="$(realpath -e "$STERLING_UNIFIED_SOURCE_ROOT")"
sterling_card_path "$PIN"
sterling_card_path "$(dirname "$STERLING_UNIFIED_PYTHON")"
export STERLING_ROOT="$PIN" PYTHONPATH="$PIN/backend:$PIN" STERLING_LIVE_EXECUTION=0
SCRATCH="$(mktemp -d "$STERLING_WORK/tmp/unified-observer.XXXXXX")"
trap 'rmdir "$SCRATCH" 2>/dev/null || true' EXIT
export STERLING_STATE_ROOT="$SCRATCH" STERLING_DB_PATH="$SCRATCH/offline.sqlite3"
cd "$PIN"
"$STERLING_UNIFIED_PYTHON" -B "$ROOT/backend/scripts/observe_stepup_unified_adopted.py" "$@"
