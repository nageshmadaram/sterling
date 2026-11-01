#!/usr/bin/env bash
# Liveness supervisor for the Sterling backend.
#
# Starts the backend and probes a cheap endpoint every 60 seconds. A process that
# merely exists is not healthy: the previous outage had a live worker that answered
# nothing. Three consecutive connection/timeout failures restart the backend.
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

# Logs can hold broker and bot identifiers (a Telegram token once reached a
# rotated log), so they are owner-only, including files that predate this line.
umask 077
mkdir -p logs
chmod 700 logs
chmod 600 logs/*.log logs/*.gz 2>/dev/null || true
LOG=logs/supervisor.log

log() { echo "$(date -Is) [supervisor] $*" | tee -a "$LOG"; }

BACKEND_PID=""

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
  ./run_backend.sh >> logs/backend.log 2>&1 &
  BACKEND_PID=$!
  log "started backend pid=$BACKEND_PID; grace ${STARTUP_GRACE}s"
  monitor_wait "$STARTUP_GRACE" || true
}

# RT-01 fix: use SIGTERM first with a 60-second grace period so the Python
# lifespan handler can run record_shutdown(), checkpoint WAL, and cancel tasks.
# SIGKILL only as last resort. Previous pkill -9 caused instant termination
# with no shutdown record, no WAL checkpoint, and no traceback.
stop_backend() {
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    log "sending SIGTERM to backend pid=$BACKEND_PID"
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

trap 'log "supervisor stopping"; stop_backend; exit 0' INT TERM

# Parse the entire long-running body before executing it. An in-place source
# update must not make Bash resume reading at an obsolete byte offset.
main() {
start_backend

failures=0
while true; do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    wait "$BACKEND_PID"; status=$?
    log "backend exited pid=$BACKEND_PID status=$status; restarting"
    sleep 2
    start_backend
    failures=0
    continue
  fi
  if curl -fsS -m "$PROBE_TIMEOUT" -o /dev/null "$PROBE_URL"; then
    if (( failures > 0 )); then
      log "probe recovered after ${failures} failure(s)"
    fi
    failures=0
  else
    failures=$((failures + 1))
    log "probe FAILED (${failures}/${MAX_FAILURES}) url=$PROBE_URL"
    if (( failures >= MAX_FAILURES )); then
      log "restarting backend after ${failures} consecutive probe failures"
      stop_backend
      start_backend
      failures=0
    fi
  fi
  rotate_log logs/backend.log
  rotate_log "$LOG"
  monitor_wait "$PROBE_INTERVAL" || true
done

}

main "$@"
