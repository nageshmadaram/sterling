#!/usr/bin/env bash
# Liveness supervisor for the Sterling backend.
#
# Starts the backend and probes a cheap endpoint every 60 seconds. A process that
# merely exists is not healthy: the previous outage had a live worker that answered
# nothing. Three consecutive connection/timeout failures restart the backend.
#
# Every stop and start is logged with its reason. The supervisor cannot see who
# sent it SIGTERM, so it logs what it can establish: the signal, the systemd job
# acting on the unit (restart vs stop), the checkout HEAD, whether a backend
# deploy was pending, and the one-line note a tool left in logs/restart-reason.
# Tools that stop or restart the unit should write that note first, e.g.
#   echo "deploy <sha> by <who>" > backend/logs/restart-reason
# (`sterlingctl stop` does). A stop with no note says so explicitly.
set -uo pipefail

cd "$(dirname "$0")"

# Liveness must stay independent of broker, database and readiness failures.
PROBE_URL="${STERLING_PROBE_URL:-http://127.0.0.1:8000/api/v1/health/live}"
PROBE_INTERVAL="${STERLING_PROBE_INTERVAL:-60}"
PROBE_TIMEOUT="${STERLING_PROBE_TIMEOUT:-30}"
MAX_FAILURES="${STERLING_PROBE_MAX_FAILURES:-3}"
STARTUP_GRACE="${STERLING_STARTUP_GRACE:-120}"
STOP_GRACE="${STERLING_STOP_GRACE:-60}"
LOG_MAX_BYTES="${STERLING_LOG_MAX_BYTES:-104857600}"   # 100 MB
LOG_KEEP="${STERLING_LOG_KEEP:-14}"
UNIT_NAME="${STERLING_UNIT_NAME:-sterling-backend.service}"
REASON_FILE="${STERLING_RESTART_REASON_FILE:-logs/restart-reason}"
HEAD_FILE="logs/supervisor.head"
DEPLOY_MARKER="${STERLING_DEPLOY_MARKER:-../.runtime/stack/backend-deploy-required}"

# Logs can hold broker and bot identifiers (a Telegram token once reached a
# rotated log), so they are owner-only, including files that predate this line.
umask 077
mkdir -p logs
chmod 700 logs
chmod 600 logs/*.log logs/*.gz 2>/dev/null || true
LOG=logs/supervisor.log

log() { echo "$(date -Is) [supervisor] $*" | tee -a "$LOG"; }

BACKEND_PID=""

checkout_head() {
  git -C .. rev-parse --short=12 HEAD 2>/dev/null || echo unknown
}

# Consume the one-line note a tool left before stopping/restarting the unit.
take_reason_note() {
  local note=""
  if [[ -f "$REASON_FILE" ]]; then
    note=$(head -c 300 "$REASON_FILE" | tr -d '\r' | tr '\n' ' ')
    rm -f "$REASON_FILE"
  fi
  printf '%s' "$note"
}

# Which systemd job is acting on the unit right now (restart, stop, ...).
systemd_job() {
  [[ -n "${INVOCATION_ID:-}" ]] || { printf 'not-under-systemd'; return; }
  command -v systemctl >/dev/null 2>&1 || { printf 'unknown'; return; }
  local job
  job=$(timeout 2 systemctl --user list-jobs --no-legend 2>/dev/null |
        awk -v unit="$UNIT_NAME" '$2==unit {print $3; exit}')
  printf '%s' "${job:-none}"
}

deploy_pending() {
  if [[ -f "$DEPLOY_MARKER" ]]; then
    head -c 12 "$DEPLOY_MARKER"
  else
    printf 'no'
  fi
}

stop_context() {
  local signal="$1" note
  note=$(take_reason_note)
  [[ -n "$note" ]] || note="unrecorded (no logs/restart-reason note: an operator or tool ran systemctl stop/restart, or the host is shutting down)"
  printf 'signal=%s systemd_job=%s head=%s deploy_pending=%s reason=%s' \
    "$signal" "$(systemd_job)" "$(checkout_head)" "$(deploy_pending)" "$note"
}

# Called once when the supervisor starts: say why we are (re)starting.
log_start_context() {
  local head previous note extra=""
  head=$(checkout_head)
  previous=$(cat "$HEAD_FILE" 2>/dev/null || true)
  note=$(take_reason_note)
  if [[ -n "$previous" && "$previous" != "$head" ]]; then
    extra=" (was $previous: checkout changed, deploy restart)"
  fi
  log "supervisor starting: head=${head}${extra} deploy_pending=$(deploy_pending)${note:+ reason=$note}"
  printf '%s\n' "$head" > "$HEAD_FILE" 2>/dev/null || true
}

# The backend appends through an inherited file descriptor, so rotation must copy
# then truncate in place; renaming the file would leave the backend writing to
# the rotated copy. A few lines written between copy and truncate can be lost,
# which is the accepted copytruncate trade-off, and far better than a log too
# large to read during an incident.
rotate_log() {
  local file="$1" size n
  [[ -f "$file" ]] || return 0
  size=$(stat -c %s "$file" 2>/dev/null || echo 0)
  (( size >= LOG_MAX_BYTES )) || return 0
  for (( n = LOG_KEEP - 1; n >= 1; n-- )); do
    [[ -f "$file.$n.gz" ]] && mv -f "$file.$n.gz" "$file.$((n + 1)).gz"
  done
  rm -f "$file.$((LOG_KEEP + 1)).gz"
  cp -p "$file" "$file.1" && : > "$file" && gzip -f "$file.1" &&
    log "rotated $file (${size} bytes) to $file.1.gz; keeping ${LOG_KEEP}"
}

# Detect child death during grace and probe intervals, rather than trusting a
# listener that may belong to another launcher. wait records the actual status.
monitor_wait() {
  local remaining="$1" status
  while (( remaining > 0 )); do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
      wait "$BACKEND_PID"; status=$?
      log "backend exited pid=$BACKEND_PID status=$status"
      return 1
    fi
    sleep 1
    remaining=$((remaining - 1))
  done
}

start_backend() {
  local why="${1:-supervisor start}"
  ./run_backend.sh >> logs/backend.log 2>&1 &
  BACKEND_PID=$!
  log "started backend pid=$BACKEND_PID; grace ${STARTUP_GRACE}s; reason=$why"
  monitor_wait "$STARTUP_GRACE" || true
}

# RT-01 fix: use SIGTERM first with a 60-second grace period so the Python
# lifespan handler can run record_shutdown(), checkpoint WAL, and cancel tasks.
# SIGKILL only as last resort. Previous pkill -9 caused instant termination
# with no shutdown record, no WAL checkpoint, and no traceback.
stop_backend() {
  local why="${1:-supervisor stop}"
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    log "sending SIGTERM to backend pid=$BACKEND_PID; reason=$why"
    kill -TERM "$BACKEND_PID" 2>/dev/null || true
    for _ in $(seq 1 "$STOP_GRACE"); do
      kill -0 "$BACKEND_PID" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$BACKEND_PID" 2>/dev/null; then
      log "backend did not stop gracefully after ${STOP_GRACE}s; escalating to SIGKILL"
      kill -9 "$BACKEND_PID" 2>/dev/null || true
    fi
  fi
  sleep 2
}

on_signal() {
  local context
  context=$(stop_context "$1")
  log "supervisor stopping: $context"
  stop_backend "supervisor received SIG$1"
  exit 0
}
trap 'on_signal TERM' TERM
trap 'on_signal INT' INT

# Parse the entire long-running body before executing it. An in-place source
# update must not make Bash resume reading at an obsolete byte offset.
main() {
log_start_context
start_backend "supervisor start"

failures=0
while true; do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    wait "$BACKEND_PID"; status=$?
    log "backend exited pid=$BACKEND_PID status=$status; restarting"
    sleep 2
    start_backend "previous backend exited with status $status"
    failures=0
    continue
  fi
  probe_err=$(curl -fsS -m "$PROBE_TIMEOUT" -o /dev/null "$PROBE_URL" 2>&1)
  probe_rc=$?
  if (( probe_rc == 0 )); then
    if (( failures > 0 )); then
      log "probe recovered after ${failures} failure(s)"
    fi
    failures=0
  else
    failures=$((failures + 1))
    log "probe FAILED (${failures}/${MAX_FAILURES}) url=$PROBE_URL curl_exit=$probe_rc ${probe_err:0:200}"
    if (( failures >= MAX_FAILURES )); then
      log "restarting backend after ${failures} consecutive probe failures (timeout ${PROBE_TIMEOUT}s each)"
      stop_backend "liveness probe failed ${failures}x"
      start_backend "liveness probe failed ${failures}x"
      failures=0
    fi
  fi
  rotate_log logs/backend.log
  rotate_log "$LOG"
  monitor_wait "$PROBE_INTERVAL" || true
done

}

main "$@"
