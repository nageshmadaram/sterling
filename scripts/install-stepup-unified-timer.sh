#!/usr/bin/env bash
# Explicit local operator action. Installs disabled research units only.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
CONFIG="$ROOT/.runtime/stepup-unified-config/unified-research.json"
ENVFILE="$ROOT/.runtime/stepup-unified-config/unified-research.env"
UNITS="$HOME/.config/systemd/user"
SERVICE=sterling-unified-research.service
TIMER=sterling-unified-research.timer
if [[ "${1:-}" != --install-disabled || "$#" != 1 ]]; then
  printf 'Usage: %s --install-disabled\n' "$0" >&2
  exit 2
fi
[[ "$(realpath -e "$HOME/Sterling")" == "$ROOT" ]] || { echo "Run from the canonical Sterling checkout" >&2; exit 2; }
[[ -f "$CONFIG" && ! -L "$CONFIG" && -O "$CONFIG" ]]
[[ -f "$ENVFILE" && ! -L "$ENVFILE" && -O "$ENVFILE" ]]
for path in "$CONFIG" "$ENVFILE"; do
  mode="$(stat -c %a "$path")"
  (( (8#$mode & 077) == 0 )) || { echo "Private config permissions required" >&2; exit 2; }
done
if systemctl --user is-active --quiet "$SERVICE" || systemctl --user is-active --quiet "$TIMER" || systemctl --user is-enabled --quiet "$TIMER"; then
  echo "Existing active or enabled Unified research units; stop and review separately" >&2
  exit 2
fi
# Check the mount without loading private credentials or writing application data.
python3 - "$CONFIG" "$ENVFILE" <<'PY'
import json, os, stat, sys
from pathlib import Path
marker=Path.home()/".config/sterling/storage-card.json"
st=marker.lstat()
if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
    raise SystemExit("Unsafe Sterling card configuration")
mount=Path(json.loads(marker.read_text())["mountpoint"])
if not mount.is_absolute() or not mount.is_mount() or mount.resolve()!=mount:
    raise SystemExit("Sterling card unavailable")
for raw in sys.argv[1:]:
    path=Path(raw).resolve(strict=True)
    if not path.is_relative_to(mount) or path.stat().st_dev!=mount.stat().st_dev:
        raise SystemExit("Research config outside Sterling card")
PY
systemd-analyze --user verify "$ROOT/ops/systemd/$SERVICE" "$ROOT/ops/systemd/$TIMER"
mkdir -p "$UNITS"
for unit in "$SERVICE" "$TIMER"; do
  if [[ -e "$UNITS/$unit" || -L "$UNITS/$unit" ]]; then
    cmp -s "$ROOT/ops/systemd/$unit" "$UNITS/$unit" || {
      echo "Existing different unit must be reviewed: $unit" >&2; exit 2;
    }
  fi
done
for unit in "$SERVICE" "$TIMER"; do
  if [[ ! -e "$UNITS/$unit" ]]; then
    install -m 600 "$ROOT/ops/systemd/$unit" "$UNITS/$unit"
  fi
done
systemctl --user daemon-reload
echo "UNIFIED_TIMER=INSTALLED_NOT_ENABLED"
echo "CAPTURE_STARTED=FALSE"
echo "LIVE_EXECUTION=FALSE"
