#!/usr/bin/env bash
# Sterling private-development deploy: one command, no mandatory reviews/tests
# or full recovery jobs. The normal runtime trading safeguards remain active.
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
  # The installed timer invokes the same checked-out deployment command.
  # No additional repository clone, backup job, or CI runner is created.
  [[ "$(realpath "$HOME/Sterling")" == "$ROOT" ]] || fail 'Install on the Sterling host at ~/Sterling'
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/sterling-routine-deploy.service" <<'UNIT'
[Unit]
Description=Sterling private-development main branch publisher
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=%h/Sterling
ExecStart=/bin/bash scripts/deploy.sh --poll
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
  # Enable only after the source checkout contains this entrypoint.
fi
exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
if ! flock -n 9; then
  report in_progress 'Existing deployment owns lock; inspect sterling-routine-deploy.service; do not restart or remove lock'
  [[ "$mode" == --poll ]] && exit 0
  exit 75
fi
phase=source
[[ "$(realpath "$HOME/Sterling")" == "$ROOT" ]] || fail 'PRODUCTION_ROOT_REQUIRED: deploy only from the configured production checkout'
[[ "$(git branch --show-current)" == main ]] || fail 'Production checkout must be on main'
git diff --quiet HEAD -- && git diff --cached --quiet || fail 'DIRTY_PRODUCTION: preserve changes in a separate development worktree; no automatic stash or overwrite'
[[ -z "$(git ls-files --others --exclude-standard -- backend/app backend/main.py frontend/src scripts)" ]] ||
  fail 'UNTRACKED_RUNTIME_SOURCE: relocate development-only source to a worktree; no automatic deletion'
phase=storage
# Check the actual runtime filesystem, not just the block device RO flag.
# A tiny durable probe catches an aborted journal that still appears mounted
# rw. This is a write-availability observation, not a filesystem health test.
# Never attempt repair, remount or disk migration from a deployment.
if ! timeout 15s python3 - <<'PYSTORAGE'
import errno, os, pathlib, tempfile, sys
root = pathlib.Path.cwd()
paths = (root, root / "backend", root / ".runtime" / "stack")
try:
    for path in paths:
        if path.is_symlink() or not path.is_dir():
            print("STORAGE_PATH_UNAVAILABLE=" + str(path.relative_to(root)), file=sys.stderr)
            sys.exit(1)
        if os.statvfs(path).f_flag & os.ST_RDONLY:
            print("STORAGE_READ_ONLY=" + str(path.relative_to(root)), file=sys.stderr)
            sys.exit(1)
    # The runtime checkpoint directory is the actual observed failure path.
    # No production database, application state or credentials are modified.
    with tempfile.NamedTemporaryFile(prefix=".deploy-write-probe-", dir=paths[-1]) as probe:
        probe.write(b"sterling deployment write check\n")
        probe.flush()
        os.fsync(probe.fileno())
except OSError as exc:
    print("STORAGE_ERRNO=" + str(exc.errno) + " CODE=" +
          errno.errorcode.get(exc.errno, "UNKNOWN"), file=sys.stderr)
    sys.exit(1)
PYSTORAGE
then
  fail 'STORAGE_UNAVAILABLE: do not restart, build, repair or remount; restore healthy writable storage before resuming'
fi
phase=fetch
report running "Following canonical main"
timeout 60s git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
target="$(git rev-parse 'origin/main^{commit}')"
head="$(git rev-parse HEAD)"
git merge-base --is-ancestor "$head" "$target" || fail 'Local main has diverged; no forced overwrite'
backend_sha() {
  local body
  body="$(curl -fsS --noproxy '*' --max-time 8 http://127.0.0.1:8000/api/v1/health/live)" || return 1
  python3 -c 'import json,re,sys
try:
    d=json.load(sys.stdin); s=d.get("backend_sha","")
    if d.get("alive") is True and re.fullmatch("[0-9a-f]{40}",s): print(s)
    else: sys.exit(1)
except (ValueError, TypeError, AttributeError): sys.exit(1)' <<<"$body"
}
phase=backend_health
running=""
for attempt in 1 2 3; do
  if running="$(backend_sha)"; then break; fi
  report retrying "Backend health attempt $attempt/3"
  [[ "$attempt" == 3 ]] || sleep 2
done
[[ -n "$running" ]] || fail 'BACKEND_HEALTH_UNAVAILABLE: inspect sterling-backend.service; no forced restart'
git merge-base --is-ancestor "$running" "$target" || fail 'Running backend is not an ancestor of main'
if ! git diff --quiet "$running" "$target" -- backend/requirements.txt backend/requirements.lock.txt backend/alembic backend/alembic.ini deploy/systemd; then
  phase=technical_procedure
  git diff --name-status "$running" "$target" -- backend/requirements.txt backend/requirements.lock.txt backend/alembic backend/alembic.ini deploy/systemd >&2
  fail 'TECHNICAL_PROCEDURE_REQUIRED: dependency, explicit schema migration or unit change; inspect git diff running..target; execute applicable installation/migration procedure separately'
fi
restart=false
if ! git diff --quiet "$running" "$target" -- backend scripts/serve_frontend.mjs frontend/vite.config.ts frontend/buildBackendFingerprint.ts frontend/src/utils/api.ts frontend/src/appearance/preferences.ts; then
  restart=true
fi
if [[ "$restart" == true ]]; then
  # Private development: require local exposure and durable HALT, but do not
  # depend on broker network inventory. Strict restart-ready remains available
  # for live/public release procedures. No trading admission is changed.
  git diff --quiet "$running" "$head" -- backend || fail 'Running backend source differs from checkout; reconcile before restart'
  phase=restart_safety
  report running 'Checking local managed exposure and durable HALT (private development)'
  if ! STERLING_ROOT="$ROOT" bash -c "$(git show "$target:scripts/sterlingctl")" sterlingctl restart-ready-dev; then
    fail 'RESTART_SAFETY_DEFERRED: resolve reported local runtime condition; timer will retry'
  fi
  [[ "$(backend_sha)" == "$running" ]] || fail 'Backend changed while reading restart safety'
fi
phase=checkout
if [[ "$head" != "$target" ]]; then
  git merge --ff-only "$target"
fi
if [[ "$mode" == --install ]]; then
  systemctl --user daemon-reload
  systemctl --user enable --now sterling-routine-deploy.timer
  printf '%s\n' 'Automatic main-branch deployment timer enabled.'
fi
if [[ "$restart" == true ]]; then
  phase=backend_restart
  printf 'Restarting halted backend for %s\n' "$target"
  systemctl --user restart --no-block sterling-backend.service
  deadline=$((SECONDS+180))
  until [[ "$(backend_sha 2>/dev/null || true)" == "$target" ]]; do
    (( SECONDS < deadline )) || fail 'Backend did not report target identity; inspect service journal'
    sleep 3
  done
  running="$target"
fi
# Cleanup is independent of release completion and runs in a separate unit.
# Throttle scheduling on healthy polls; leases and exact-public checks remain
# enforced by cleanup_merged_branches.py. Never hold the deploy lock for Git push.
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
phase=web_recovery
# Only recover a failed managed web unit, not an intentionally stopped unit.
# Never reset-failed, kill processes, or restart the trading backend.
web_state="$(timeout 10s systemctl --user show sterling-web.service -p ActiveState --value)"
if [[ "$web_state" == failed ]]; then
  if ! timeout 20s python3 - "$target" <<'PYWEB'
import pathlib, re, subprocess, sys
from scripts.web_entrypoint import parse_execstart, reviewed_argv
root = pathlib.Path.cwd()
target = sys.argv[1]
def show(prop):
    return subprocess.check_output(
        ["systemctl", "--user", "show", "sterling-web.service", "-p", prop, "--value"],
        text=True, timeout=5).strip()
try:
    if show("ActiveState") != "failed" or show("MainPID") != "0":
        sys.exit(1)
    if pathlib.Path(show("WorkingDirectory")).resolve() != root:
        sys.exit(1)
    argv = parse_execstart(show("ExecStart"))
    source = pathlib.Path(argv[1])
    pin = root / "scripts" / (".sterling-web-" + target + ".py")
    reviewed_argv(argv, root, pin)
    if not source.is_file() or source.is_symlink():
        sys.exit(1)
    if source.name == "sterling_stack.py":
        revision = target
    else:
        match = re.fullmatch(r"\.sterling-web-([a-f0-9]{40})\.py", source.name)
        if not match:
            sys.exit(1)
        revision = match.group(1)
    expected = subprocess.check_output(["git", "rev-parse", "--verify",
        revision + ":scripts/sterling_stack.py"], text=True, timeout=5).strip()
    actual = subprocess.check_output(["git", "hash-object", str(source)],
        text=True, timeout=5).strip()
    if expected != actual:
        sys.exit(1)
except (OSError, ValueError, IndexError, subprocess.SubprocessError):
    sys.exit(1)
PYWEB
  then
    fail 'WEB_RECOVERY_UNVERIFIED: failed unit does not match trusted managed source; preserve existing services'
  fi
  [[ "$(backend_sha)" == "$running" ]] || fail 'BACKEND_IDENTITY_CHANGED: no web recovery'
  report running 'Starting failed verified web service; trading backend preserved'
  timeout 20s systemctl --user start --no-block sterling-web.service ||
    fail 'WEB_START_FAILED: inspect sterling-web.service; no forced reset'
  ready=false
  for attempt in 1 2 3 4 5 6; do
    if timeout 15s ./sterling.sh status | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("manager_running") is True and d.get("gateway_running") is True and d.get("backend_ready") is True and d.get("backend_process_verified") is True else 1)' 2>/dev/null; then
      ready=true
      break
    fi
    report retrying "Web recovery observation $attempt/6"
    sleep 3
  done
  [[ "$ready" == true ]] || fail 'WEB_RECOVERY_PENDING: no backend restart; next poll observes service state'
elif [[ "$web_state" != active ]]; then
  fail "WEB_SERVICE_NOT_ACTIVE: $web_state; preserve intentionally stopped or transitioning service"
fi
phase=web_manager
manager_transition="$(python3 - "$target" "$head" "$running" <<'PYMANAGER'
import json, pathlib, re, subprocess, sys
target, head, running = sys.argv[1:]
def blob(revision):
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", revision + ":scripts/sterling_stack.py"],
        text=True, timeout=10).strip()
try:
    s = json.loads(subprocess.check_output(["./sterling.sh", "status"], timeout=20))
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
  *) fail 'WEB_MANAGER_UNAVAILABLE: inspect sterling-web.service and manager identity; no forced restart' ;;
esac
phase=publication
# A healthy already-published build needs no repeated npm build or restart.
# The existing publisher performs atomic build promotion and public checks.
if python3 - "$target" <<'PY'
import json, subprocess, sys
try:
    s=json.loads(subprocess.check_output(["./sterling.sh","status"],timeout=12))
    assert s.get("release_ref")=="origin/main" and s.get("release_auto_fetch") is True
    from scripts.sterling_release import verified_local
    assert s.get("release_commit")==sys.argv[1] and verified_local(sys.argv[1])
except Exception:
    sys.exit(1)
PY
then
  if [[ "$mode" == --poll ]]; then
    # No rebuild/restart for an already serving release. Cleanup verifies public
    # identity itself and does nothing when no safely merged candidates exist.
    phase=verified_local
    # Checkpoints are observations, never restart or trading authorization.
    # A previously verified release with current exact local identity is not
    # a new release. Avoid re-running expensive publication verification each
    # poll; the independent cleanup job still checks fresh public identity.
    if python3 - "$target" "$running" <<'CHECKPOINT'
import json, pathlib, sys
try:
    target, backend = sys.argv[1:]
    path = pathlib.Path(".runtime/stack/release-checkpoints") / (target + ".json")
    d = json.loads(path.read_text())
    assert d.get("schema") == 1 and d.get("target") == target
    assert d.get("backend") == backend and d.get("phase") == "verified"
    assert d.get("authorizes_new_entries") is False
except Exception:
    sys.exit(1)
CHECKPOINT
    then
      phase=already_published
      report current 'Current local identity matches previously verified release; no new build or public probe'
      schedule_cleanup
      exit 0
    fi
    # A previous public probe may have failed after local promotion. Reuse
    # the exact release verifier, never rebuild an already installed build.
    if python3 scripts/sterling_release.py verify --sha "$target"; then
      phase=verified
      report complete 'Exact local/public release verified'
      schedule_cleanup
      exit 0
    fi
    fail 'VERIFICATION_DEFERRED: local release retained; see exact verifier error above; automatic retry'
  fi
  python3 scripts/sterling_release.py verify --sha "$target"
else
  python3 scripts/sterling_release.py deploy --sha "$target" --yes --updates auto --ci advisory --public required
fi
phase=verified
printf 'DEPLOYED=%s\n' "$target"
report complete 'Exact local/public release verified'
schedule_cleanup
printf '%s\n' 'No full tests, CI approval, independent review, backup capture or restore drill requested by routine deploy.'
