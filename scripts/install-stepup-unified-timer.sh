#!/usr/bin/env bash
# Explicit local operator action. Installs disabled research units only.
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
CONFIG="$HOME/.config/sterling/unified-research.json"
ENVFILE="$HOME/.config/sterling/unified-research.env"
UNITS="$HOME/.config/systemd/user"
SERVICE=sterling-unified-research.service
TIMER=sterling-unified-research.timer
if [[ "${1:-}" != --install-disabled || "$#" != 1 ]]; then
  printf 'Usage: %s --install-disabled\n' "$0" >&2
  exit 2
fi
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
