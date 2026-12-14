#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
source "$ROOT/scripts/sterling_sd_workspace.sh"
sterling_card_workspace
sterling_card_path "$ROOT"
UNITDIR="$HOME/.config/systemd/user"
mkdir -p "$UNITDIR"
BACKUP="$(mktemp -d "$STERLING_WORK/config/storage-pressure-units-XXXXXX")"
for name in sterling-storage-pressure.service sterling-storage-pressure.timer; do
  if [[ -e "$UNITDIR/$name" ]]; then cp -p "$UNITDIR/$name" "$BACKUP/$name"; fi
  install -m 600 "$ROOT/ops/systemd/$name" "$UNITDIR/$name"
done
systemctl --user daemon-reload
systemctl --user enable --now sterling-storage-pressure.timer
systemctl --user start sterling-storage-pressure.service
systemctl --user is-active sterling-storage-pressure.timer
