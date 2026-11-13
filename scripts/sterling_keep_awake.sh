#!/usr/bin/env bash
# Keep the Sterling host awake while the backend runs, without ever gating the
# backend on logind.
#
# Why this exists: the backend used to start *inside* systemd-inhibit. Right
# after a reboot, a lingering user service has no login session yet, and
# logind's polkit policy refuses the handle-lid-switch lock to a user without
# a session (sleep and idle locks are allowed). systemd-inhibit then exited
# with "Access denied" before the supervisor ran, so the backend failed and
# came up only on systemd's retry 10 seconds later.
#
# This runs as its own unit (sterling-keep-awake.service). It holds the full
# sleep:idle:handle-lid-switch lock when logind allows it; until then it holds
# the sleep:idle lock it is allowed and retries the full lock every 30 s.
set -u

WHO="${STERLING_INHIBIT_WHO:-sterling}"
WHY="${STERLING_INHIBIT_WHY:-Sterling backend running (market-hours trading)}"
RETRY="${STERLING_INHIBIT_RETRY_SECONDS:-30}"
INHIBIT="${STERLING_INHIBIT_BIN:-systemd-inhibit}"

log() { printf '%s [keep-awake] %s\n' "$(date -Is)" "$*"; }

while :; do
  # Holds the lock until stopped. A denied lock returns at once, non-zero.
  "$INHIBIT" --what=sleep:idle:handle-lid-switch --who="$WHO" --why="$WHY" \
    --mode=block sleep infinity && exit 0
  log "full lock refused (normally: no login session yet); holding sleep:idle, retrying in ${RETRY}s"
  # Hold what is allowed while waiting. If even this is refused (logind down),
  # wait anyway so a failure never becomes a busy loop.
  "$INHIBIT" --what=sleep:idle --who="$WHO" --why="$WHY (lid lock pending login)" \
    --mode=block sleep "$RETRY" || sleep "$RETRY"
done
