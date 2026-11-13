#!/usr/bin/env bash
# Move the Sterling sleep/lid-switch inhibitor out of the backend's start path.
#
# Before: sterling-backend.service started the supervisor *through*
# systemd-inhibit. After a reboot logind refuses the lid-switch lock until a
# login session exists, systemd-inhibit exits "Access denied", and the backend
# fails its first start. After: the backend starts directly and
# sterling-keep-awake.service holds the locks, retrying until logind allows them.
#
# Usage (from the Sterling checkout on the host):
#   scripts/install_keep_awake.sh            # install; backend switches at its next restart
#   scripts/install_keep_awake.sh --restart  # also restart the backend now (refused in NSE hours)
#   scripts/install_keep_awake.sh --rollback # restore the previous drop-in
#
# It never changes safe mode, live execution, broker sessions or trading state.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
DROPIN_DIR="$UNIT_DIR/sterling-backend.service.d"
BACKEND=sterling-backend.service
KEEP=sterling-keep-awake.service
MODE="${1:-install}"

say() { printf '[keep-awake] %s\n' "$*"; }
die() { printf '[keep-awake] BLOCKED: %s\n' "$*" >&2; exit 1; }

market_hours() {
  # NSE cash/F&O session plus a margin; holidays are not excluded (conservative).
  local dow hm
  dow=$(TZ=Asia/Kolkata date +%u); hm=$(TZ=Asia/Kolkata date +%H%M)
  [[ $dow -le 5 && 10#$hm -ge 845 && 10#$hm -le 1600 ]]
}

restart_backend() {
  market_hours && die "NSE market hours (08:45–16:00 IST, Mon–Fri): keep-awake is installed, but the backend was NOT restarted. Re-run with --restart after the close."
  mkdir -p "$ROOT/backend/logs"
  echo "keep-awake: start backend outside systemd-inhibit (scripts/install_keep_awake.sh)" \
    > "$ROOT/backend/logs/restart-reason"
  systemctl --user restart "$BACKEND"
  say "backend restarted; waiting for /health/live"
  for _ in $(seq 1 60); do
    curl -fsS --max-time 3 http://127.0.0.1:8000/api/v1/health/live >/dev/null 2>&1 && { say "backend live"; return 0; }
    sleep 2
  done
  die "backend did not answer /health/live within 120 s; see: journalctl --user -u $BACKEND -n 60"
}

if [[ "$MODE" == "--rollback" ]]; then
  latest=$(ls -1t "$DROPIN_DIR"/*.conf.bak-keep-awake-* 2>/dev/null | head -1 || true)
  [[ -n "$latest" ]] || die "no backup found in $DROPIN_DIR"
  target="${latest%.bak-keep-awake-*}"
  cp -p "$latest" "$target"
  systemctl --user disable --now "$KEEP" 2>/dev/null || true
  systemctl --user daemon-reload
  say "restored $target from $(basename "$latest"); restart the backend outside market hours to apply"
  exit 0
fi

[[ "$MODE" == "install" || "$MODE" == "--restart" ]] || die "unknown option $MODE"
command -v systemd-inhibit >/dev/null || die "systemd-inhibit not found"
[[ -x "$ROOT/scripts/sterling_keep_awake.sh" ]] || chmod 755 "$ROOT/scripts/sterling_keep_awake.sh"
systemctl --user cat "$BACKEND" >/dev/null 2>&1 || die "$BACKEND is not installed for this user"

# Find the file that wraps ExecStart in systemd-inhibit. Only a drop-in is edited.
wrapped=""
for f in "$DROPIN_DIR"/*.conf; do
  [[ -f "$f" ]] && grep -Eq '^[[:space:]]*ExecStart=.*systemd-inhibit' "$f" && wrapped="$f"
done
if [[ -z "$wrapped" ]]; then
  if systemctl --user cat "$BACKEND" | grep -Eq '^[[:space:]]*ExecStart=.*systemd-inhibit'; then
    die "systemd-inhibit is in the main unit file, not a drop-in; edit it by hand (see deploy/systemd/sterling-keep-awake.service)"
  fi
  say "backend ExecStart is not wrapped in systemd-inhibit; installing the keep-awake unit only"
else
  new=$(mktemp)
  trap 'rm -f "$new"' EXIT
  set +e
  python3 "$ROOT/scripts/keep_awake_dropin.py" "$wrapped" > "$new"
  rc=$?
  set -e
  case $rc in
    0) ;;
    3) say "$(basename "$wrapped") already migrated" ;;
    *) die "could not safely rewrite $wrapped (left unchanged)" ;;
  esac
  if [[ $rc -eq 0 ]]; then
    backup="$wrapped.bak-keep-awake-$(date +%Y%m%dT%H%M%S)"
    cp -p "$wrapped" "$backup"
    install -m 644 "$new" "$wrapped"
    say "rewrote $(basename "$wrapped") (backup: $(basename "$backup"))"
    diff -u "$backup" "$wrapped" || true
  fi
fi

install -m 644 "$ROOT/deploy/systemd/$KEEP" "$UNIT_DIR/$KEEP"
systemctl --user daemon-reload
systemctl --user enable --now "$KEEP"
say "$KEEP enabled and running"
systemctl --user show "$BACKEND" -p ExecStart --value | head -1

if [[ "$MODE" == "--restart" ]]; then
  restart_backend
else
  say "the running backend keeps its current lock until its next restart; run with --restart outside market hours to switch now"
fi
systemd-inhibit --list --no-pager 2>/dev/null | grep -i sterling || say "no sterling inhibitor listed yet (keep-awake retries every 30 s until logind allows it)"
