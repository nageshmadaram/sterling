#!/usr/bin/env bash
# Independent source-only observer: no broker imports, DB or order routes.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
: "${STERLING_UNIFIED_PYTHON:?Installed interpreter required}"
sterling_card_path "$(dirname "$STERLING_UNIFIED_PYTHON")"
export STERLING_LIVE_EXECUTION=0 PYTHONPATH="$ROOT/backend:$ROOT"
cd "$ROOT"
exec "$STERLING_UNIFIED_PYTHON" -B -m scripts.capture_stepup_unified_php "$@"
