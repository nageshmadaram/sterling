#!/usr/bin/env bash
# Exact-candidate tests, canonical publication and routine halted maintenance.
# Does not change SAFE MODE, kill switch, broker credentials or trading config.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0 SYSTEMD_PAGER=cat
ROOT="$(realpath "$HOME/Sterling")"
MEDIA="$(dirname "$ROOT")"
BASE=be7504320753c646eac4f73004ea43608353e1ef
TARGET="${1:?exact candidate required}"
REPO=nageshmadaram/sterling
PR=951
PY="$ROOT/backend/.venv/bin/python"
fail(){ printf 'APEX RELEASE INCOMPLETE: %s | evidence=%s\n' "$*" "${E:-none}" >&2; exit 2; }
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || fail "invalid SHA"
mountpoint -q "$MEDIA" || fail "production filesystem unavailable"
test -x "$PY"
cd -P "$ROOT"
git cat-file -e "$TARGET^{commit}"
git merge-base --is-ancestor "$BASE" "$TARGET"
git diff --check "$BASE" "$TARGET"
E="$MEDIA/apex-execution-release-$TARGET"
[[ ! -L "$E" ]] || fail "unexpected evidence symlink"
mkdir -p "$E"
exec 8>"$E/runner.lock"
flock -n 8 || fail "another candidate runner owns the lock"
trap 'echo "STOPPED at line $LINENO | evidence=$E" >&2' ERR
if [[ ! -f "$E/validated-sha" || "$(cat "$E/validated-sha")" != "$TARGET" ]]; then
  git show "$TARGET:scripts/validate_apex_execution.sh" | bash -s -- "$TARGET" 2>&1 | tee "$E/validation.log"
  grep -Fxq "APEX_TARGETED_TESTS_PASSED=$TARGET" "$E/validation.log"
  printf '%s\n' "$TARGET" > "$E/validated-sha"
else
  echo "Reusing exact-candidate validation: $TARGET"
fi
[[ "$(git branch --show-current)" == main ]] || fail "production checkout not main"
git diff --quiet HEAD -- && git diff --cached --quiet || fail "preserve local tracked changes"
command -v gh >/dev/null || fail "authenticated GitHub CLI required"
gh auth status --hostname github.com >/dev/null 2>&1 || fail "GitHub CLI authentication unavailable"
backend_sha(){
  curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live |
    "$PY" -c 'import json,re,sys; d=json.load(sys.stdin); s=d.get("backend_sha",""); assert d.get("alive") is True and re.fullmatch("[0-9a-f]{40}",s); print(s)'
}
closed(){
  STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" "$PY" - <<'PY'
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.kite_engine.market_hours import session_phase
assert session_phase(datetime.now(ZoneInfo("Asia/Kolkata")),exchange="NFO")=="closed"
PY
}
halted(){
  timeout 60s scripts/sterlingctl safe status | tee "$E/safety.log"
  grep -Eq '^SAFE MODE[[:space:]]+ON' "$E/safety.log" || fail "safe mode not proven"
  grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' "$E/safety.log" || fail "kill switch not proven"
  grep -Eq '^New trades[[:space:]]+BLOCKED' "$E/safety.log" || fail "new entries not proven blocked"
}
entry_disabled(){
  local pid
  pid="$(systemctl --user show sterling-backend.service -p MainPID --value)"
  "$PY" - "$pid" <<'PY'
import sys
from pathlib import Path
pid=int(sys.argv[1])
assert pid>0
env=dict(x.split(b"=",1) for x in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0") if b"=" in x)
assert env.get(b"STERLING_APEX_AUTOMATIC_ENTRY")!=b"1", "APEX automatic entry must remain disabled for maintenance release"
print("APEX automatic entry configuration: OFF")
PY
}
closed || fail "maintenance requires confirmed closed market"
exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
flock -n 9 || fail "routine deployment already owns the lock"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
main="$(git rev-parse origin/main)"
dev="$(git rev-parse origin/dev)"
running="$(backend_sha)"
if [[ "$main" == "$BASE" ]]; then
  [[ "$dev" == "$BASE" && "$running" == "$BASE" && "$(git rev-parse HEAD)" == "$BASE" ]] || fail "canonical refs or running source differ from expected base"
else
  [[ "$(git rev-parse "$main^{tree}")" == "$(git rev-parse "$TARGET^{tree}")" ]] || fail "main is not exact candidate tree"
  [[ "$dev" == "$BASE" || "$dev" == "$main" ]] || fail "dev contains independent changes"
  [[ "$running" == "$BASE" || "$running" == "$main" ]] || fail "unexpected running identity"
fi
halted
entry_disabled
timeout 60s scripts/sterlingctl restart-ready | tee "$E/restart-ready.log"
closed
if [[ "$main" == "$BASE" ]]; then
  gh pr view "$PR" --repo "$REPO" --json headRefOid,baseRefName,state,isDraft |
    "$PY" -c 'import json,sys; p=json.load(sys.stdin); assert p["headRefOid"]==sys.argv[1] and p["baseRefName"]=="main" and p["state"]=="OPEN"' "$TARGET"
  if [[ "$(gh pr view "$PR" --repo "$REPO" --json isDraft --jq .isDraft)" == true ]]; then
    gh pr ready "$PR" --repo "$REPO"
  fi
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
  [[ "$(git rev-parse origin/main)" == "$BASE" && "$(git rev-parse origin/dev)" == "$BASE" ]] || fail "canonical refs changed during preflight"
  gh pr merge "$PR" --repo "$REPO" --merge --match-head-commit "$TARGET"
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
  main="$(git rev-parse origin/main)"
fi
[[ "$(git rev-parse "$main^{tree}")" == "$(git rev-parse "$TARGET^{tree}")" ]] || fail "main tree differs from validated candidate"
gh pr view "$PR" --repo "$REPO" --json state,headRefOid,mergeCommit |
  "$PY" -c 'import json,sys; p=json.load(sys.stdin); assert p["state"]=="MERGED" and p["headRefOid"]==sys.argv[1] and p["mergeCommit"]["oid"]==sys.argv[2]' "$TARGET" "$main"
git push origin "$main:refs/heads/dev"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
[[ "$(git rev-parse origin/main)" == "$main" && "$(git rev-parse origin/dev)" == "$main" ]] || fail "canonical refs not synchronized"
printf '%s\n' "$main" > "$E/canonical-sha"
echo "MAIN_DEV_SYNCHRONIZED=$main"
flock -u 9
# Routine deploy repeats fresh restart authorization and public verification.
bash scripts/deploy.sh | tee "$E/deploy.log"
[[ "$(backend_sha)" == "$main" && "$(git rev-parse HEAD)" == "$main" ]] || fail "deployed backend identity differs"
python3 scripts/sterling_release.py verify --sha "$main" | tee "$E/public-verify.log"
halted
entry_disabled
echo "APEX_EXECUTION_RELEASE_VERIFIED=$main"
echo "LIVE_TRADING_NOT_ACTIVATED"
echo "EVIDENCE=$E"
