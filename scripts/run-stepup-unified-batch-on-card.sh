#!/usr/bin/env bash
# Offline coordinator only; no capture, broker calls or order execution.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
export STERLING_LIVE_EXECUTION=0
exec /usr/bin/python3 -B "$ROOT/backend/scripts/stepup_unified_batch.py" "$@"
