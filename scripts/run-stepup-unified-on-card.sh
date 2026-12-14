#!/usr/bin/env bash
# Managed host entrypoint: verify storage before importing application code.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
: "${STERLING_UNIFIED_SOURCE_ROOT:?Pinned research checkout required}"
: "${STERLING_UNIFIED_PYTHON:?Research interpreter required}"
[[ "$STERLING_UNIFIED_SOURCE_ROOT" == /* && "$STERLING_UNIFIED_PYTHON" == /* ]]
PINNED="$(realpath -e -- "$STERLING_UNIFIED_SOURCE_ROOT")"
sterling_card_path "$PINNED"
sterling_card_path "$(dirname -- "$STERLING_UNIFIED_PYTHON")"
test -x "$STERLING_UNIFIED_PYTHON"
test -f "$PINNED/backend/scripts/run_stepup_unified_daily.py"
CONFIG="$STERLING_WORK/config/unified-research.json"
sterling_card_path "$CONFIG"
# Validate all configured I/O destinations before application imports. The
# daily launcher retains its authorization, source, scope and reserve checks.
/usr/bin/python3 -B - "$STERLING_CARD" "$STERLING_WORK" "$CONFIG" <<'PY'
import json, os, stat, subprocess, sys
from pathlib import Path
card, work, cfg = map(Path, sys.argv[1:])
def require_card(path):
    if not isinstance(path, str) or not Path(path).is_absolute():
        raise SystemExit("SD_PATH_NOT_ABSOLUTE")
    p = Path(path)
    resolved = p.resolve()
    if resolved != p or not resolved.is_relative_to(card):
        raise SystemExit("SD_PATH_OUTSIDE_CARD_OR_SYMLINK")
    ancestor = resolved
    while not ancestor.exists():
        ancestor = ancestor.parent
    target = subprocess.check_output(
        ["findmnt", "-rn", "-o", "TARGET", "-T", str(ancestor)],
        text=True).strip()
    if target != str(card) or ancestor.stat().st_dev != card.stat().st_dev:
        raise SystemExit("SD_PATH_WRONG_MOUNT")
    return resolved
require_card(str(cfg))
info = cfg.lstat()
if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
    raise SystemExit("PRIVATE_RESEARCH_CONFIG_REQUIRED")
doc = json.loads(cfg.read_text())
for key in ("source_db", "research_root", "settings"):
    require_card(doc[key])
for key in ("classification", "universe_config", "publish_state_root", "php_reference_external_root"):
    if doc.get(key):
        require_card(doc[key])
if doc.get("publish_state_root"):
    import re
    scope = doc.get("account_scope", "")
    if not isinstance(scope, str) or not re.fullmatch(r"[a-f0-9]{24}", scope):
        raise SystemExit("INVALID_RESEARCH_SCOPE")
    require_card(str(Path(doc["publish_state_root"]) / "data" / "stepup-unified" / scope))
    require_card(str(Path(doc["publish_state_root"]) / "data" / "stepup-unified-reconstructed" / scope))
if type(doc.get("minimum_free_bytes")) is not int or doc["minimum_free_bytes"] < 2 * 1024**3:
    raise SystemExit("SD_RESERVE_BELOW_2_GIB")
PY
export STERLING_ROOT="$PINNED" PYTHONPATH="$PINNED/backend:$PINNED"
export STERLING_LIVE_EXECUTION=0
# Do not inherit a state or database override pointing back to the root disk.
export STERLING_STATE_ROOT="$STERLING_WORK/research"
export STERLING_DB_PATH="$STERLING_WORK/research/bootstrap.sqlite3"
cd "$PINNED"
case "${1:-}" in
  "") [[ $# == 0 ]];;
  --check) [[ $# == 1 ]];;
  *) echo 'Only --check or scheduled capture supported' >&2; exit 2;;
esac
exec "$STERLING_UNIFIED_PYTHON" -B -m scripts.run_stepup_unified_daily --config "$CONFIG" "$@"
