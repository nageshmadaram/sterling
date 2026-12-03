#!/usr/bin/env bash
# Host-only coordinated maintenance for the exact, validated PR #930 merge.
# This file is delivered through an isolated operator ref, not merged to main.
set -Eeuo pipefail
umask 077
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
ROOT="$(pwd -P)"
BASE=a193e07ab9613400ffb28b9eb6705c61e1301fe1
CANDIDATE=24cabfa94d93adb6b25d271398312563027192be
TARGET=7e9a61c1defd61d8e9ab2373fa7dea3daa5a4b72
OLD_TAG=sterling-maintenance-20261203-a193e07ab961
TAG=sterling-maintenance-20261203-7e9a61c1defd
QA="$ROOT/.runtime/maintenance-evidence/apex-history-qa-ZVVJiGzb"
E="$ROOT/.runtime/maintenance-evidence/apex-history-deploy-XqriS7Fr"
export STERLING_ROOT="$ROOT" STERLING_PYTHON="$ROOT/backend/.venv/bin/python"
export STERLING_DEPLOY_EXPECTED_SHA="$TARGET"
export PYTHONPATH="$ROOT/backend:$ROOT" PYTHONUNBUFFERED=1
export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0 SYSTEMD_PAGER=cat
PY="$STERLING_PYTHON"
[[ -d "$E" && ! -L "$E" && -x "$PY" ]] || { echo 'BLOCKED: known evidence directory or test interpreter missing' >&2; exit 2; }
fail() { echo "BLOCKED: $* | EVIDENCE=$E" >&2; exit 2; }
trap 'echo "STOPPED at line $LINENO | EVIDENCE=$E" >&2' ERR
HEARTBEAT=
trap 'if [[ -n "${HEARTBEAT:-}" ]]; then kill "$HEARTBEAT" 2>/dev/null || true; fi' EXIT
exec 9>"${XDG_RUNTIME_DIR:?}/sterling-history-deployment.lock"
flock -n 9 || fail 'Another history deployment owns the lock'
echo "EVIDENCE=$E"
runlog() {
  local name="$1" started="$SECONDS" rc=0
  shift
  echo "=== $name ==="
  if [[ -e "$E/$name.log" ]]; then
    mv "$E/$name.log" "$E/$name.log.previous-$(date +%s%N)"
  fi
  (
    while sleep 15; do
      echo "[HEARTBEAT] $name | elapsed=$((SECONDS-started))s | still running" >&2
    done
  ) &
  HEARTBEAT=$!
  "$@" 2>&1 | tee "$E/$name.log" || rc=$?
  kill "$HEARTBEAT" 2>/dev/null || true
  wait "$HEARTBEAT" 2>/dev/null || true
  HEARTBEAT=
  (( rc == 0 )) || fail "$name exited $rc"
  printf '%s PASS\n' "$name" >> "$E/checkpoints.txt"
}
backend_sha() {
  curl -fsS --max-time 10 http://127.0.0.1:8000/api/v1/health/live |
    "$PY" -c 'import json,sys; d=json.load(sys.stdin); assert d.get("alive") is True; print(d["backend_sha"])'
}
pid() { timeout 15s systemctl --user show sterling-backend.service -p MainPID --value; }
safety() {
  local text
  text="$(timeout 60s ./scripts/sterlingctl safe status)" || fail 'Safety status unavailable'
  printf '%s\n' "$text" | tee -a "$E/safety.log"
  grep -Eq '^SAFE MODE[[:space:]]+ON' <<< "$text" || fail 'SAFE MODE not proven'
  grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' <<< "$text" || fail 'Kill switch not proven'
  grep -Eq '^New trades[[:space:]]+BLOCKED' <<< "$text" || fail 'New entries not proven blocked'
}
clean() {
  local lock status
  lock="$(git rev-parse --path-format=absolute --git-path index.lock)"
  [[ ! -e "$lock" && ! -L "$lock" ]] || fail "Git index lock exists: $lock (do not delete blindly)"
  status="$(git status --porcelain)"
  [[ -z "$status" ]] || { printf '%s\n' "$status"; fail 'Unexpected working-tree changes'; }
}
check_history() {
  "$PY" - "$E/history-before.json" "$1" <<'PY'
import json, sqlite3, sys
from pathlib import Path
from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_path
load_sterling_env()
file = Path(sys.argv[1])
path = state_path("data/apex-signals.sqlite3").resolve(strict=True)
with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=2) as db:
    db.execute("PRAGMA query_only=ON")
    rows = db.execute("SELECT scope,signal_id FROM apex_signals WHERE session_date='2026-12-02' ORDER BY scope,signal_id").fetchall()
assert len(rows) >= 27, "Expected at least 27 persisted emissions"
if not file.exists():
    assert sys.argv[2] == "capture", "Pre-release history identity evidence missing"
    with file.open("x") as f:
        json.dump(rows,f)
else:
    before = set(map(tuple,json.loads(file.read_text())))
    assert len(before)>=27 and before.issubset(set(rows)), "Historical emissions missing"
print("HISTORICAL SIGNAL IDENTITIES PRESERVED:",len(rows),flush=True)
PY
}
snapshot_from_log() {
  "$PY" - "$1" <<'PY'
import json,re,sys
from pathlib import Path
log=Path(sys.argv[1]).read_text()
match=re.search(r"(?m)^recovery ([0-9a-f]{64})\s*\n",log)
assert match,"Recovery snapshot identity missing"
rest=log[match.end():]
receipt=json.JSONDecoder().raw_decode(rest[rest.index("{"):])[0]
assert receipt["snapshot_id"]==match.group(1)
assert receipt["restore_verified"] is True
assert receipt["temporary_capture_removed"] is True
print(match.group(1))
PY
}
verify_receipt() {
  "$PY" - "$1" "$2" <<'PY'
import json,re,sys
from pathlib import Path
from datetime import datetime,timezone
from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_root
from app.core.recovery_store import configured_recovery
from app.core.backup_manifest import MAX_BACKUP_AGE
load_sterling_env()
snapshot,sha=sys.argv[1:]
assert re.fullmatch(r"[0-9a-f]{64}",snapshot),"Invalid snapshot identity"
path=state_root()/"data/manifests/recovery_receipts"/(snapshot+".json")
assert path.is_file() and not path.is_symlink(),"Verified receipt missing"
r=json.loads(path.read_text())
config=configured_recovery()
assert config is not None
assert r["snapshot_id"]==snapshot and r["release_sha"]==sha
assert r["repository"]==str(config[0].resolve(strict=True))
assert r["restore_verified"] is True
created=datetime.fromisoformat(r["created_at"])
verified=datetime.fromisoformat(r["verified_at"])
now=datetime.now(timezone.utc)
assert created.tzinfo is not None and verified.tzinfo is not None,"Recovery timestamps missing timezone"
assert created<=verified<=now,"Invalid recovery receipt chronology"
assert now-created<=MAX_BACKUP_AGE,"Recovery is no longer current; fresh capture required"
print("RECOVERY RECEIPT: exact release verified, age seconds:",int((now-created).total_seconds()))
PY
}
echo "=== Verify exact reviewed source ==="
[[ "$(cat "$QA/candidate.txt")" == "$CANDIDATE" ]] || fail 'QA candidate mismatch'
for check in backend frontend typescript; do
  grep -qx "$check PASS" "$QA/summary.txt" || fail "$check acceptance missing"
done
[[ "$(git branch --show-current)" == main ]] || fail 'Run from local main'
clean
timeout 90s git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
[[ "$(git rev-parse origin/main)" == "$TARGET" && "$(git rev-parse origin/dev)" == "$TARGET" ]] || fail 'Remote canonical branches changed'
[[ "$(git rev-parse "$CANDIDATE^{tree}")" == "$(git rev-parse "$TARGET^{tree}")" ]] || fail 'Validated tree mismatch'
HEAD_SHA="$(git rev-parse HEAD)"
RUNNING="$(backend_sha)"
[[ "$HEAD_SHA" == "$RUNNING" ]] || fail "Checkout/runtime mismatch; inspect previous deployment: HEAD=$HEAD_SHA backend=$RUNNING"
[[ "$RUNNING" == "$BASE" || "$RUNNING" == "$TARGET" ]] || fail "Unexpected running release $RUNNING"
[[ "$(df -PB1 "$ROOT" | awk 'NR==2 {print $4}')" -ge 3221225472 ]] || fail 'Less than 3 GiB free'
STATE="$("$PY" - <<'PY'
from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_root
load_sterling_env()
print(state_root().resolve(strict=True))
PY
)"
FROZEN="$STATE/data/manifests/release.json"
LANES="$STATE/data/manifests/strategies"
if [[ "$RUNNING" == "$BASE" ]]; then
  export STERLING_RELEASE_TAG="$OLD_TAG"
  safety
  check_history capture
  runlog stage-ui "$PY" scripts/stage_immutable_ui.py "$TARGET"
  runlog verify-existing-release ./scripts/sterlingctl verify
  # Avoid expensive recovery reproof until every active real broker account
  # can actually be queried. This early observation is NOT restart approval.
  runlog broker-preflight timeout 120s ./scripts/sterlingctl exposure
  grep -qx 'TOTAL EXPOSURE: 0' "$E/broker-preflight.log" || fail 'Broker flatness not established'
  # Reuse the completed capture only after exact receipt and freshness checks.
  # The mandatory maintenance check below materializes and re-proves recovery
  # and takes a NEW broker observation immediately before the restart sequence.
  if [[ -f "$E/backup-pre.log" ]] &&
     grep -qx 'backup-pre PASS' "$E/checkpoints.txt" 2>/dev/null; then
    PRE="$(snapshot_from_log "$E/backup-pre.log")"
    verify_receipt "$PRE" "$BASE"
    echo 'Completed pre-release capture reused; fresh maintenance authorization still required'
  else
    runlog backup-pre ./scripts/sterlingctl backup
    PRE="$(snapshot_from_log "$E/backup-pre.log")"
    verify_receipt "$PRE" "$BASE"
  fi
  CONFIG="$("$PY" - <<'PY'
from app.core.runtime_env import load_sterling_env
from app.core.recovery_store import configured_recovery
load_sterling_env()
c=configured_recovery()
assert c is not None
for p in c: print(p)
PY
)"
  mapfile -t RECOVERY <<< "$CONFIG"
  [[ "${#RECOVERY[@]}" == 3 ]] || fail 'Invalid recovery configuration'
  BEFORE_PID="$(pid)"
  [[ "$BEFORE_PID" =~ ^[1-9][0-9]*$ ]] || fail 'Backend PID unavailable'
  runlog maintenance-authorization ./scripts/sterlingctl recovery-maintenance-check "$PRE" "${RECOVERY[@]}"
  "$PY" - "$E/maintenance-authorization.log" "$BASE" <<'PY'
import json,sys
from pathlib import Path
log=Path(sys.argv[1]).read_text()
start=log.find('{\n  "maintenance_restart_allowed"')
assert start>=0,"Maintenance verdict missing"
d=json.JSONDecoder().raw_decode(log[start:])[0]
expected={"maintenance_restart_allowed":True,"restore_passed":True,
          "running_sha":sys.argv[2],"backup_sha":sys.argv[2],
          "local_positions":0,"unresolved_intents":0,"broker_positions":0,
          "safe_mode_active":True,"operator_state":"HALTED",
          "authorizes_new_entries":False,"dev_simulation_only_exception":False,
          "blockers":[],"restore_failures":[]}
for key,value in expected.items():
    assert d.get(key)==value,(key,d.get(key),value)
print("MAINTENANCE AUTHORIZATION: PASS")
PY
  [[ -f "$FROZEN" && -d "$LANES" && ! -L "$FROZEN" && ! -L "$LANES" ]] || fail 'Old frozen manifests unavailable'
  mkdir -p "$E/rollback"
  [[ ! -e "$E/rollback/release-original.json" && ! -e "$E/rollback/strategies-original" ]] || fail 'Previous archive exists; inspect before restart'
  if [[ ! -e "$E/rollback/release.json" && ! -e "$E/rollback/strategies" ]]; then
    cp -a "$FROZEN" "$LANES" "$E/rollback/"
  fi
  cmp "$FROZEN" "$E/rollback/release.json"
  diff -qr "$LANES" "$E/rollback/strategies"
  safety
  clean
  [[ "$(backend_sha)" == "$BASE" && "$(pid)" == "$BEFORE_PID" && "$(git rev-parse HEAD)" == "$BASE" ]] || fail 'Backend changed during maintenance authorization'
  echo '=== Fast-forward and restart backend once ==='
  git merge --ff-only "$TARGET"
  [[ "$(git rev-parse HEAD)" == "$TARGET" ]] || fail 'Fast-forward mismatch'
  if git rev-parse --verify "refs/tags/$TAG^{}" >/dev/null 2>&1; then
    [[ "$(git rev-parse "refs/tags/$TAG^{}")" == "$TARGET" ]] || fail 'Release tag mismatch'
  else
    git tag -a "$TAG" "$TARGET" -m 'APEX five-session history maintenance release'
  fi
  export STERLING_RELEASE_TAG="$TAG"
  mkdir -p backend/logs
  printf 'APEX history maintenance %s; rollback %s; evidence %s\n' "$TARGET" "$BASE" "$E" > backend/logs/restart-reason
  timeout 30s systemctl --user restart --no-block sterling-backend.service
  deadline=$((SECONDS+180))
  until [[ "$(backend_sha 2>/dev/null || true)" == "$TARGET" ]]; do
    (( SECONDS < deadline )) || fail 'Backend readiness deadline exceeded'
    echo 'Waiting for reviewed backend identity'
    sleep 3
  done
  printf 'backend-deployed PASS\n' >> "$E/checkpoints.txt"
else
  echo 'Reviewed backend already running; no repeat restart or pre-release capture'
  [[ -f "$E/rollback/release.json" && -d "$E/rollback/strategies" ]] || fail 'Original rollback evidence missing'
  [[ -f "$E/maintenance-authorization.log" ]] || fail 'Maintenance authorization evidence missing'
fi
export STERLING_RELEASE_TAG="$TAG"
[[ "$(git rev-parse "refs/tags/$TAG^{}")" == "$TARGET" ]] || fail 'Exact local release tag missing'
safety
check_history verify
clean
echo '=== Freeze / resume exact new release ==='
if [[ -f "$FROZEN" ]]; then
  manifest_sha="$("$PY" - "$FROZEN" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
assert not p.is_symlink()
print(json.loads(p.read_text())["build"]["runtime_sha"])
PY
)"
  if [[ "$manifest_sha" == "$BASE" ]]; then
    [[ -d "$LANES" && ! -L "$LANES" && ! -e "$E/rollback/release-original.json" && ! -e "$E/rollback/strategies-original" ]] || fail 'Unexpected old manifest archive state'
    cmp "$FROZEN" "$E/rollback/release.json"
    diff -qr "$LANES" "$E/rollback/strategies"
    mv "$FROZEN" "$E/rollback/release-original.json"
    mv "$LANES" "$E/rollback/strategies-original"
  elif [[ "$manifest_sha" != "$TARGET" ]]; then
    fail "Unexpected frozen release $manifest_sha"
  fi
fi
if [[ ! -e "$FROZEN" ]]; then
  [[ ! -e "$LANES" && -f "$E/rollback/release-original.json" && -d "$E/rollback/strategies-original" ]] || fail 'Partial freeze or archive; preserve and inspect'
  runlog freeze-release ./scripts/sterlingctl freeze
fi
runlog verify-release ./scripts/sterlingctl verify
echo '=== Post-release recovery ==='
if [[ -s "$E/post-snapshot.txt" ]]; then
  POST="$(cat "$E/post-snapshot.txt")"
  [[ "$POST" =~ ^[0-9a-f]{64}$ ]] || fail 'Invalid recorded post-release snapshot'
  verify_receipt "$POST" "$TARGET"
  echo 'Verified existing exact-release recovery receipt; no repeat capture'
else
  runlog backup-post ./scripts/sterlingctl backup
  POST="$(snapshot_from_log "$E/backup-post.log")"
  verify_receipt "$POST" "$TARGET"
  printf '%s\n' "$POST" > "$E/post-snapshot.txt"
fi
runlog verify-after-backup ./scripts/sterlingctl verify
timeout 90s git push origin "refs/tags/$TAG"
echo '=== Publish and verify, without restarting web supervisor ==='
"$PY" - <<'PY'
import json,subprocess
s=json.loads(subprocess.check_output(["./sterling.sh","status"],timeout=20))
assert s.get("manager_running") is True and s.get("gateway_running") is True
assert s.get("release_ref")=="origin/main" and s.get("release_auto_fetch") is True
print("Existing canonical publisher: VERIFIED")
PY
probe() {
  "$PY" - "$TARGET" <<'PY'
import json,sys,urllib.request,urllib.error
from scripts.release_probe import probe_headers
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
opener=urllib.request.build_opener(NoRedirect())
target=sys.argv[1]
checks=[("http://127.0.0.1:8000/api/v1/health/live","backend_sha"),
        ("http://127.0.0.1:5180/sterling-build.json","sha"),
        ("http://127.0.0.1:5180/__sterling_web_health","release_commit"),
        ("https://www.sterlinghq.me/sterling-build.json","sha"),
        ("https://www.sterlinghq.me/__sterling_web_health","release_commit")]
failed=False
for url,key in checks:
    req=urllib.request.Request(url,headers={"Accept":"application/json",**probe_headers(url),
        "User-Agent":"Sterling-Launcher/1","x-sterling-launcher":"1"})
    try:
        with opener.open(req,timeout=15) as response:
            data=json.load(response)
        assert data.get(key)==target and (key!="backend_sha" or data.get("alive") is True)
        print("PASS:",url,flush=True)
    except urllib.error.HTTPError as exc:
        print("NOT VERIFIED:",url,"HTTP",exc.code,flush=True);failed=True
    except (OSError,ValueError,AssertionError) as exc:
        print("NOT VERIFIED:",url,type(exc).__name__,flush=True);failed=True
raise SystemExit(1 if failed else 0)
PY
}
if ! probe; then
  # The old supervisor may already have auto-published this exact SHA.
  # A one-shot promotion is safe only after source and backend match.
  if bash scripts/promote_prebuilt_ui.sh 2>&1 | tee "$E/publish-ui.log"; then
    echo 'Prebuilt publisher completed'
  else
    echo 'Publisher returned nonzero; verify actual identities before deciding failure' >&2
  fi
fi
probe || fail 'Publication not verified; retain working release and resume this runner, no rollback or repeat restart'
check_history verify
safety
printf 'production PASS\n' > "$E/summary.txt"
echo '=========================================='
echo 'APEX HISTORY DEPLOYMENT VERIFIED'
echo "RELEASE=$TARGET"
echo "RECOVERY=$POST"
echo "EVIDENCE=$E"
echo 'LIVE TRADING REMAINS BLOCKED'
echo '=========================================='
