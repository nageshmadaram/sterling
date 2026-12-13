#!/usr/bin/env bash
# Explicit operator invocation, separate from scheduled research and deployment.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
: "${STERLING_UNIFIED_PYTHON:?Set the installed card-backed research Python}"
sterling_card_path "$(dirname -- "$STERLING_UNIFIED_PYTHON")"
test -x "$STERLING_UNIFIED_PYTHON"
export STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" STERLING_LIVE_EXECUTION=0
cd "$ROOT"
exec "$STERLING_UNIFIED_PYTHON" -B -m scripts.recover_stepup_dynamic_history \
    --config "$STERLING_WORK/config/unified-research.json" "$@"
