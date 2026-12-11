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
trap 'rc=$?; report failed "exit=$rc; inspect journalctl --user -u sterling-routine-deploy.service"; exit "$rc"' ERR
mode="${1:-}"
[[ $# -le 1 && ( -z "$mode" || "$mode" == --install || "$mode" == --poll || "$mode" == --status ) ]] || fail 'Usage: bash scripts/deploy.sh [--install|--poll|--status]'
if [[ "$mode" == --status ]]; then
  [[ "$(realpath "$HOME/Sterling")" == "$ROOT" ]] || fail 'PRODUCTION_ROOT_REQUIRED: status describes the configured host'
  printf 'CHECKOUT=%s\nLAST_FETCHED_MAIN=%s\n' "$(git rev-parse HEAD)" "$(git rev-parse origin/main)"
  findmnt -T "$ROOT" -o SOURCE,FSTYPE,OPTIONS || true
  systemctl --user show sterling-routine-deploy.service \
    -p ActiveState -p SubState -p Result -p MainPID || true
  systemctl --user show sterling-routine-deploy.timer \
    -p ActiveState -p NextElapseUSecMonotonic || true
  systemctl --user show sterling-branch-cleanup.service \
    -p ActiveState -p SubState -p Result || true
  journalctl --user -u sterling-routine-deploy.service -n 15 --no-pager -o cat || true
  printf 'STATUS_ONLY: no deployment, restart, backup or verification requested\n'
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
ExecStart=/bin/bash -o pipefail -c "git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main && git show origin/main:scripts/deploy.sh | /bin/bash -s -- --poll"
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
  systemctl --user start sterling-routine-deploy.service || result=$?
  journalctl --user -u sterling-routine-deploy.service -n 25 --no-pager -o cat || true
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
phase=checkout
if [[ "$head" != "$target" ]]; then
  checkout_write merge --ff-only "$target"
fi
# No pre-deployment storage probe, clean-tree audit, dependency/migration
# manifest gate, broker inventory, local exposure, SAFE MODE or HALT gate.
# Native Git/filesystem/service errors still propagate. Actual dependency
# installation or migration may still be needed for a particular change.
if [[ "$restart" == true ]]; then
  phase=backend_restart
  report running 'Restarting development backend; no trading settings changed'
  systemctl --user restart sterling-backend.service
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
  systemctl --user start sterling-web.service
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
  systemctl --user restart sterling-web.service
elif [[ "$enrollment" == unknown ]]; then
  report advisory 'Publisher enrollment unverified; inspect status if the frontend does not update'
fi
phase=submitted
printf 'SUBMITTED_SHA=%s\n' "$target"
report complete 'Development update submitted; backend/frontend/public verification not required or claimed'
schedule_cleanup
