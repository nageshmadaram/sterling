#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
cd "$ROOT"
exec /usr/bin/python3 -B "$ROOT/scripts/sync_stepup_unified_research.py" "$@"
