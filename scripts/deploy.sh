#!/usr/bin/env bash
# Sterling private-development deploy: submit code and service updates without
# release certification gates. Runtime trading controls are not modified.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0 SYSTEMD_PAGER=cat GIT_PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
ROOT="$(pwd -P)"
phase=initializing
target=unknown
report() { printf 'DEPLOY_STATUS=%s PHASE=%s TARGET=%s ACTION=%s\n' "$1" "$phase" "$target" "$2" >&2; }
fail() { report blocked "$*"; exit 2; }
trap 'rc=$?; report failed "exit=$rc; inspect the current invocation and dependency state"; exit "$rc"' ERR
# A journal tail is not an invocation. Bound manual output to this request's
# wall-clock window, including manager-side failures before ExecStart.
journal_now() { date '+%Y-%m-%d %H:%M:%S.%6N'; }
journal_window() {
  local start="$1" end="$2"
  shift 2
  journalctl --user "$@" --since "$start" --until "$end" --no-pager -o short-iso-precise || true
}
show_deploy_result() {
  systemctl --user show sterling-routine-deploy.service \
    -p ActiveState -p SubState -p Result -p ExecMainStatus \
    -p ExecMainStartTimestamp -p ExecMainExitTimestamp -p InvocationID || true
}
# Keep the actual installed dependency contract. Check the card before
# stopping a healthy service, never bypass the identity/free-space guard.
storage_preflight() {
  local unit="$1" required start rc
  if ! required="$(systemctl --user show "$unit" -p Requires --value)"; then
    report blocked "SERVICE_DEPENDENCIES_UNAVAILABLE: $unit not restarted"
    return 1
  fi
  if [[ " $required " != *" sterling-storage-card.service "* ]]; then return 0; fi
  start="$(journal_now)"
  if systemctl --user start sterling-storage-card.service; then return 0; else rc=$?; fi
  report blocked "STORAGE_DEPENDENCY_FAILED: $unit not restarted (exit=$rc)"
  systemctl --user show sterling-storage-card.service -p ActiveState -p SubState -p Result -p ExecMainStatus || true
  journal_window "$start" "$(journal_now)" -u sterling-storage-card.service
  return "$rc"
}
service_action() {
  local verb="$1" unit="$2" start rc
  start="$(journal_now)"
  if systemctl --user "$verb" "$unit"; then return 0; else rc=$?; fi
  report blocked "SERVICE_ACTION_FAILED: $verb $unit (exit=$rc)"
  systemctl --user show "$unit" -p ActiveState -p SubState -p Result -p Requires -p Requisite -p BindsTo -p After || true
  systemctl --user --failed --no-legend --no-pager || true
  journal_window "$start" "$(journal_now)" -u sterling-storage-card.service
  # The user manager's unit messages contain dependency/exit status without
  # copying arbitrary application logs into the deployment receipt.
  journal_window "$start" "$(journal_now)" -u "$unit" _COMM=systemd
  return "$rc"
}
mode="${1:-}"
[[ $# -le 1 && ( -z "$mode" || "$mode" == --install || "$mode" == --poll || "$mode" == --status ) ]] || fail 'Usage: bash scripts/deploy.sh [--install|--poll|--status]'
if [[ "$mode" == --status ]]; then
  [[ "$(realpath "$HOME/Sterling")" == "$ROOT" ]] || fail 'PRODUCTION_ROOT_REQUIRED: status describes the configured host'
  printf 'CHECKOUT=%s\nLAST_FETCHED_MAIN=%s\n' "$(git rev-parse HEAD)" "$(git rev-parse origin/main)"
  findmnt -T "$ROOT" -o SOURCE,FSTYPE,OPTIONS || true
  show_deploy_result
  systemctl --user show sterling-routine-deploy.timer \
    -p ActiveState -p NextElapseUSecMonotonic || true
  systemctl --user show sterling-branch-cleanup.service \
    -p ActiveState -p SubState -p Result || true
  printf 'STATUS_ONLY: current service result above; historical logs omitted; no deployment, restart, backup or verification requested\n'
  exit 0
fi
if [[ "$mode" == --install ]]; then
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/sterling-routine-deploy.service" <<'UNIT'
[Unit]
Description=Sterling private-development main branch publisher
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=%h/Sterling
Environment=GIT_OPTIONAL_LOCKS=0
ExecStart=/bin/bash %h/Sterling/scripts/routine_deploy_worker.sh
TimeoutStartSec=25min
UNIT
  cat > "$HOME/.config/systemd/user/sterling-routine-deploy.timer" <<'UNIT'
[Unit]
Description=Follow Sterling main after Git push

[Timer]
OnActiveSec=60s
OnUnitInactiveSec=60s
Unit=sterling-routine-deploy.service

[Install]
WantedBy=timers.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now sterling-routine-deploy.timer
fi
# Manual and timer invocations use one oneshot service. Direct poll calls
# also serialize against the service via the same worktree-scoped advisory lock.
if [[ "$mode" != --poll ]]; then
  result=0
  started="$(journal_now)"
  systemctl --user start sterling-routine-deploy.service || result=$?
  finished="$(journal_now)"
  phase=request_result
  target="$(git rev-parse --verify origin/main 2>/dev/null || printf unknown)"
  journal_window "$started" "$finished" -u sterling-routine-deploy.service
  show_deploy_result
  if (( result == 0 )); then
    report complete 'Current systemd deployment request succeeded; verify release status separately'
  else
    report failed "Current systemd deployment request failed (exit=$result)"
    systemctl --user --failed --no-legend --no-pager || true
  fi
  exit "$result"
fi
phase=concurrency
# The systemd oneshot alone does not serialize direct --poll invocations.
# Serialize Sterling writers. Native Git locks are handled separately.
git_dir="$(git rev-parse --absolute-git-dir)"
exec 9>"$git_dir/sterling-deploy.flock"
if ! flock -n 9; then
  report deferred 'DEPLOY_BUSY: another Sterling poll owns the deployment lock; timer will retry'
  exit 0
fi
# Publication and every linked worktree share remote-tracking refs. A
# worktree-local deployment lock alone cannot protect those Git writes.
common="$(git rev-parse --path-format=absolute --git-common-dir)"
exec 8>"$common/sterling-publication.lock"
if ! flock -n 8; then
  report deferred 'GIT_WRITE_BUSY: publication or branch cleanup owns the common Git lock; timer will retry'
  exit 0
fi
check_index_lock() {
  local index_lock rc
  index_lock="$(git rev-parse --path-format=absolute --git-path index.lock)"
  if [[ ! -e "$index_lock" && ! -L "$index_lock" ]]; then return 0; fi
  # Read from the fetched commit so even an old checkout can recover itself.
  if git show "$target:scripts/recover_git_index_lock.py" | python3 - "$index_lock"; then
    return 0
  else
    rc=$?
  fi
  if [[ "$rc" == 75 ]]; then
    report deferred 'Index lock retained; timer will retry without restarting services'
    exit 0
  fi
  fail "Git lock recovery failed (exit=$rc); original evidence preserved"
}
checkout_write() {
  local rc index_lock
  check_index_lock
  if git "$@"; then return 0; else rc=$?; fi
  index_lock="$(git rev-parse --path-format=absolute --git-path index.lock)"
  if [[ -e "$index_lock" || -L "$index_lock" ]]; then
    # A writer could have appeared after the first check. Recover or defer,
    # then retry the native command once, never force-reset or remove edits.
    check_index_lock
    git "$@"
  else
    return "$rc"
  fi
}
phase=fetch
report running 'Following canonical main (private-development; certification deferred)'
timeout 60s git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
target="$(git rev-parse 'origin/main^{commit}')"
# Select the intended checkout. Ordinary Git conflict errors still apply;
# no hard reset, forced checkout, automatic stash or deletion of local work.
if [[ "$(git branch --show-current)" != main ]]; then
  checkout_write switch main
fi
head="$(git rev-parse HEAD)"
backend_sha() {
  local body
  body="$(curl -fsS --noproxy '*' --max-time 5 http://127.0.0.1:8000/api/v1/health/live)" || return 1
  python3 -c 'import json,re,sys
try:
    d=json.load(sys.stdin); s=d.get("backend_sha","")
    if d.get("alive") is True and re.fullmatch("[0-9a-f]{40}",s): print(s)
    else: sys.exit(1)
except (ValueError, TypeError, AttributeError): sys.exit(1)' <<<"$body"
}
# The backend observation only avoids unnecessary restarts. A missing or
# unfamiliar SHA does not block development deployment.
running="$(backend_sha 2>/dev/null || true)"
baseline="$head"
if [[ -n "$running" ]] && git cat-file -e "$running^{commit}" 2>/dev/null; then
  baseline="$running"
else
  report advisory 'Running backend identity unverified; using pre-update checkout for change detection'
fi
restart=false
if ! git diff --quiet "$baseline" "$target" -- backend scripts/serve_frontend.mjs frontend/vite.config.ts frontend/buildBackendFingerprint.ts frontend/src/utils/api.ts frontend/src/appearance/preferences.ts deploy/systemd; then
  restart=true
fi
if ! systemctl --user is-active --quiet sterling-backend.service; then
  restart=true
fi
if [[ "$restart" == true ]]; then
  phase=backend_storage
  storage_preflight sterling-backend.service
fi
phase=checkout
if [[ "$head" != "$target" ]]; then
  checkout_write merge --ff-only "$target"
fi
# No general storage/clean-tree audit, dependency/migration
# manifest gate, broker inventory, local exposure, SAFE MODE or HALT gate.
# Native Git/filesystem/service errors still propagate. Actual dependency
# installation or migration may still be needed for a particular change.
# Managed host cache paths are installed before any scheduled restart.
# Small systemd definitions remain OS metadata; application caches are on card.
if [[ -e "$HOME/.config/sterling/storage-card.json" || -L "$HOME/.config/sterling/storage-card.json" ]]; then
  if [[ "$head" != "$target" || ! -f "$HOME/.config/systemd/user/sterling-backend.service.d/99-sterling-card-runtime-cache.conf" || ! -f "$HOME/.config/systemd/user/sterling-web.service.d/99-sterling-card-runtime-cache.conf" ]]; then
    phase=card_runtime_environment
    bash scripts/install-sterling-card-runtime-env.sh
  fi
fi
if [[ "$restart" == true ]]; then
  phase=backend_restart
  report running 'Restarting development backend; no trading settings changed'
  service_action restart sterling-backend.service
fi
# Cleanup is independent of release completion and runs in a separate unit.
# Throttle scheduling on healthy polls; leases and exact-public checks remain
# enforced by cleanup_merged_branches.py. Cleanup is launched as a separate unit.
schedule_cleanup() {
  local stamp="$XDG_RUNTIME_DIR/sterling-branch-cleanup-last" now last=0
  now="$(date +%s)"
  if [[ -f "$stamp" ]]; then read -r last < "$stamp" || last=0; fi
  [[ "$last" =~ ^[0-9]+$ ]] || last=0
  if (( now >= last && now - last < 600 )); then return 0; fi
  if systemd-run --user --no-block --collect --unit=sterling-branch-cleanup \
      --property=RuntimeMaxSec=300 --property="WorkingDirectory=$ROOT" \
      /usr/bin/python3 "$ROOT/scripts/cleanup_merged_branches.py" "$target"; then
    printf '%s\n' "$now" > "$stamp" || true
  else
    report advisory 'Branch cleanup scheduling deferred; release unaffected'
  fi
}
# A pinned manager does not automatically load a new supervisor script.
# Compare the active pin's immutable blob, not merely the release SHA.
# For a canonical process, if the target changes the manager source relative
# to the pre-update checkout/backend, activate the committed reviewed pin.
phase=web_start
if ! systemctl --user is-active --quiet sterling-web.service; then
  storage_preflight sterling-web.service
  service_action start sterling-web.service
fi
phase=web_manager
manager_status="$(timeout 20s ./sterling.sh status 2>/dev/null || true)"
manager_transition="$(STERLING_MANAGER_STATUS="$manager_status" python3 - "$target" "$head" "$baseline" <<'PYMANAGER'
import json, os, pathlib, re, subprocess, sys
target, head, running = sys.argv[1:]
def blob(revision):
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", revision + ":scripts/sterling_stack.py"],
        text=True, timeout=10).strip()
try:
    s = json.loads(os.environ["STERLING_MANAGER_STATUS"])
    if not s.get("manager_running"):
        print("unavailable")
    elif s.get("manager_script_kind") == "pinned":
        pin = s.get("manager_source_sha", "")
        if not re.fullmatch(r"[a-f0-9]{40}", pin):
            print("unavailable")
        else:
            path = pathlib.Path("scripts") / (".sterling-web-" + pin + ".py")
            if path.is_symlink() or not path.is_file():
                print("unavailable")
            else:
                actual = subprocess.check_output(["git", "hash-object", str(path)], text=True, timeout=10).strip()
                print("current" if actual == blob(pin) == blob(target) else "activate" if actual == blob(pin) else "unavailable")
    elif s.get("manager_script_kind") == "canonical":
        print("activate" if blob(target) != blob(head) or blob(target) != blob(running) else "current")
    else:
        print("unavailable")
except (OSError, ValueError, TypeError, subprocess.SubprocessError):
    print("unavailable")
PYMANAGER
)"
case "$manager_transition" in
  current) ;;
  activate)
    report running 'Updating immutable web manager; broker backend unchanged'
    # Stage before activation so an old pinned manager cannot reject the build
    # while the new manager is being installed. The activation helper retains
    # its normal web lock, source proof, config rollback and backend PID guard.
    python3 scripts/stage_immutable_ui.py "$target" origin/main
    bash scripts/activate_reviewed_presentation.sh "$target"
    ;;
  *) report advisory 'Manager identity unverified; existing publisher may continue or report its own error' ;;
esac
phase=publication
# Observe publisher enrollment, not health or exact release parity.
# The normal supervisor compiles and promotes its own immutable builds.
# Do not repeatedly restart an enrolled publisher on a missing health response.
if [[ "$manager_transition" != current ]]; then
  manager_status="$(timeout 12s ./sterling.sh status 2>/dev/null || true)"
fi
enrollment="$(STERLING_MANAGER_STATUS="$manager_status" python3 - <<'PYENROLL'
import json, os, subprocess
try:
    s = json.loads(os.environ["STERLING_MANAGER_STATUS"])
    if s.get("release_ref") and isinstance(s.get("release_auto_fetch"), bool):
        print("auto" if s["release_ref"] == "origin/main" and s["release_auto_fetch"] else "manual")
    else:
        print("unknown")
except (OSError, ValueError, subprocess.SubprocessError):
    print("unknown")
PYENROLL
)"
if [[ "$enrollment" == manual ]]; then
  bash scripts/enable_remote_ui_updates.sh
  storage_preflight sterling-web.service
  service_action restart sterling-web.service
elif [[ "$enrollment" == unknown ]]; then
  report advisory 'Publisher enrollment unverified; inspect status if the frontend does not update'
fi
phase=submitted
printf 'SUBMITTED_SHA=%s\n' "$target"
report complete 'Development update submitted; backend/frontend/public verification not required or claimed'
schedule_cleanup

# Run only the committed bridge, independently of the production publisher.
if ! systemd-run --user --no-block --collect --unit=sterling-instabox-bridge \
    --property=RuntimeMaxSec=115min --property=UMask=0077 \
    /bin/bash -o pipefail -c '
      set -eu
      if [[ -e "$HOME/.config/sterling/storage-card.json" ]]; then
        # Legacy receipts/disable marker must not be lost or replayed by a
        # silent state-directory switch. Preserve them for explicit migration.
        legacy="${XDG_STATE_HOME:-$HOME/.local/state}/sterling/instabox/bridge"
        source "$1/scripts/sterling_sd_workspace.sh"
        sterling_card_workspace
        sterling_card_path "$1"
        if [[ -e "$legacy" && "$legacy" != "$XDG_STATE_HOME/sterling/instabox/bridge" ]]; then
          echo "INSTABOX_LEGACY_STATE_MIGRATION_REQUIRED; no remote job launched"
          exit 0
        fi
      fi
      git -C "$1" show "$2:tools/instabox-qa/scripts/bridge.py" | /usr/bin/python3 -I - "$1" "$2"
    ' -- "$ROOT" "$target"; then
  report advisory 'InstaBox bridge busy or unavailable; next deployment poll retries'
fi
