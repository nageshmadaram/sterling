#!/usr/bin/env bash
# Exact-tree maintenance publication. No order admission, grant provisioning,
# automatic safety overrides, force pushes or production conflict resolution.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0 SYSTEMD_PAGER=cat
BASE="be7504320753c646eac4f73004ea43608353e1ef"
PCR="1be5c4ee2099671f3b50982b28d8b66029b03289"
TARGET="${1:?exact reviewed candidate SHA required}"
BRANCH="integration/pcr-intelligence-20261203"
MOUNT="/run/media/$USER/3331-6535/SterlingHQ/Development"
DEV="$MOUNT/PCR"
MEDIA="/run/media/$USER/STERLING-CARD"
ROOT="$(realpath "$HOME/Sterling")"
PY="$ROOT/backend/.venv/bin/python"
fail(){ printf 'BLOCKED: %s | EVIDENCE=%s\n' "$*" "${E:-not-created}" >&2; exit 2; }
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] || fail "Invalid target"
mountpoint -q "$MOUNT" && mountpoint -q "$MEDIA" || fail "SD mounts unavailable"
[[ "$ROOT" == "$MEDIA/Sterling" && -x "$PY" ]] || fail "Unexpected production root or interpreter"
WORK="$(realpath "$(cat "$DEV/current-worktree")")"
case "$WORK" in "$DEV/worktrees/"*) ;; *) fail "Unexpected development checkout";; esac
[[ "$(stat -c %d "$WORK")" == "$(stat -c %d "$MOUNT")" &&
   "$(stat -c %d "$WORK")" != "$(stat -c %d "$ROOT")" &&
   "$(stat -c %d "$WORK")" != "$(stat -c %d "$HOME")" ]] || fail "Development isolation unproven"
[[ "$(stat -c %d "$(realpath "$WORK/frontend/node_modules")")" == "$(stat -c %d "$MOUNT")" ]] || fail "Dependencies outside development volume"
[[ -z "$(git -C "$WORK" status --porcelain)" ]] || fail "Preserving development edits"
for file in backend/.env frontend/.env.local; do
  [[ ! -e "$WORK/$file" && ! -L "$WORK/$file" ]] || fail "Unexpected development credentials"
done
reserve(){ (( $(df -PB1 "$1" | awk 'NR==2{print $4}') >= $2 )) || fail "Insufficient capacity on $1"; }
reserve "$DEV" $((8*1024*1024*1024))
reserve "$MEDIA" $((4*1024*1024*1024))
E="$(mktemp -d "$DEV/evidence/pcr-maintenance-XXXXXXXX")"
echo "EVIDENCE=$E"
trap 'echo "STOPPED at line $LINENO | EVIDENCE=$E" >&2' ERR
exec 8>"$DEV/maintenance-validation.lock"
flock -n 8 || fail "Another PCR validation is running"
git -C "$WORK" fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
[[ "$(git -C "$WORK" rev-parse origin/main)" == "$BASE" &&
   "$(git -C "$WORK" rev-parse origin/dev)" == "$BASE" &&
   "$(git -C "$WORK" rev-parse "origin/$BRANCH")" == "$TARGET" ]] || fail "Canonical refs or candidate changed"
git -C "$WORK" merge-base --is-ancestor "$BASE" "$TARGET"
git -C "$WORK" merge-base --is-ancestor "$PCR" "$TARGET"
case "$(git -C "$WORK" rev-parse HEAD)" in "$PCR"|"$TARGET"|9ee12e80fd5a66e4be01b1374dd4d44c27269c33) ;; *) fail "Unexpected development revision";; esac
git -C "$WORK" diff --check "$BASE" "$TARGET"
git -C "$WORK" diff --quiet "$BASE" "$TARGET" -- backend/requirements.txt backend/requirements.lock.txt backend/alembic backend/alembic.ini deploy/systemd frontend/package-lock.json frontend/package.json || fail "Dependency or explicit migration change"
git -C "$WORK" switch --detach "$TARGET"
mkdir -p "$E"/{home,tmp,cache,config,data,state}
touch "$E/config/"{user,global}.npmrc
mkdir -p "$DEV/browser-cache"
clean_env(){
  env -i PATH="$(dirname "$PY"):$PATH" HOME="$E/home" TMPDIR="$E/tmp" TMP="$E/tmp" TEMP="$E/tmp" \
    XDG_CACHE_HOME="$E/cache" XDG_CONFIG_HOME="$E/config" XDG_DATA_HOME="$E/data" XDG_STATE_HOME="$E/state" \
    npm_config_cache="$E/cache/npm" npm_config_userconfig="$E/config/user.npmrc" npm_config_globalconfig="$E/config/global.npmrc" \
    PLAYWRIGHT_BROWSERS_PATH="$DEV/browser-cache" API_TARGET=http://127.0.0.1:1 \
    LANG=C.UTF-8 TZ=Asia/Kolkata CI=true NO_COLOR=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 STERLING_UNDER_TEST=1 \
    "$@"
}
echo "=== Full frontend regression and build ==="
cd "$WORK/frontend"
clean_env ./node_modules/.bin/tsc --noEmit 2>&1 | tee "$E/typescript.log"
clean_env npm run test -- --run --maxWorkers=2 2>&1 | tee "$E/frontend.log"
clean_env npm run build 2>&1 | tee "$E/build.log"
echo "=== Full backend regression ==="
cd "$WORK/backend"
clean_env "$PY" -B -m pytest -q --tb=short --basetemp="$E/tmp/pytest" --junitxml="$E/backend.xml" tests 2>&1 | tee "$E/backend.log"
reserve "$DEV" $((8*1024*1024*1024))
echo "=== Isolated responsive research browser fixtures ==="
cd "$WORK/frontend"
# Install only on the existing development volume, never the production
# account or a browser with the operator's credentials.
clean_env ./node_modules/.bin/playwright install chromium 2>&1 | tee "$E/browser-install.log"
clean_env ./node_modules/.bin/playwright test -c playwright.research.config.ts --retries=0 2>&1 | tee "$E/browser-research.log"
clean_env ./node_modules/.bin/playwright test -c playwright.chain-positioning.config.ts --retries=0 2>&1 | tee "$E/browser-chain.log"
[[ "$(git -C "$WORK" rev-parse HEAD)" == "$TARGET" && -z "$(git -C "$WORK" status --porcelain)" ]] || fail "Candidate changed during testing"
printf '%s\n' "$TARGET" > "$E/validated-sha"
echo "INTEGRATED_SOFTWARE_VALIDATION=PASS"
echo "=== Production maintenance preflight ==="
cd "$ROOT"
[[ "$(git branch --show-current)" == main && "$(git rev-parse HEAD)" == "$BASE" ]] || fail "Production checkout does not match exact base"
git diff --quiet HEAD -- && git diff --cached --quiet || fail "Preserving tracked production edits"
backend_sha(){ curl -fsS --max-time 10 http://127.0.0.1:8000/api/v1/health/live | "$PY" -c 'import json,sys; d=json.load(sys.stdin); assert d["alive"] is True; print(d["backend_sha"])'; }
[[ "$(backend_sha)" == "$BASE" ]] || fail "Running backend not exact base"
market_closed(){
 STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" "$PY" -B - <<'PY'
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.kite_engine.market_hours import session_phase
for venue in ("NFO","BFO"):
    assert session_phase(datetime.now(ZoneInfo("Asia/Kolkata")),exchange=venue)=="closed"
PY
}
safety(){
  timeout 90s scripts/sterlingctl safe status | tee "$E/safety.log"
  grep -Eq '^SAFE MODE[[:space:]]+ON' "$E/safety.log" || fail "SAFE MODE not proven"
  grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' "$E/safety.log" || fail "Kill switch not proven"
  grep -Eq '^New trades[[:space:]]+BLOCKED' "$E/safety.log" || fail "New entries not proven blocked"
  timeout 90s scripts/sterlingctl restart-ready | tee "$E/restart-ready.log"
}
market_closed || fail "Closed session not proven"
exec 9>"${XDG_RUNTIME_DIR:?}/sterling-routine-deploy.lock"
flock -n 9 || fail "Another deployment owns the lock"
safety
# Reuse only a fresh encrypted, restore-verified receipt matching the running
# base AND a repository snapshot that is still accessible.
STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" "$PY" -B - "$BASE" <<'PY' | tee "$E/recovery-gate.log"
import sys
from app.core.runtime_env import load_sterling_env
from app.core.recovery_store import configured_recovery,latest_receipt,recovery_age
load_sterling_env()
cfg=configured_recovery()
assert cfg is not None, "Encrypted recovery unavailable"
receipt=latest_receipt(cfg[0])
assert receipt.get("release_sha")==sys.argv[1] and receipt.get("restore_verified") is True, "Fresh exact-base recovery required"
age=recovery_age()
assert age is not None and age[0] is True, "Recovery age or repository availability unverified"
print("RECOVERY_RECEIPT: PASS",receipt["snapshot_id"])
PY
reserve "$MEDIA" $((4*1024*1024*1024))
safety
market_closed || fail "Market state changed"
[[ "$(backend_sha)" == "$BASE" && "$(git rev-parse HEAD)" == "$BASE" ]] || fail "Running identity changed"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
[[ "$(git rev-parse origin/main)" == "$BASE" && "$(git rev-parse origin/dev)" == "$BASE" && "$(git rev-parse "origin/$BRANCH")" == "$TARGET" ]] || fail "Refs changed during validation"
echo "=== Publish exact validated maintenance revision ==="
# Non-forced atomic fast-forward: either both canonical refs move or neither.
git push --atomic origin "$TARGET:refs/heads/main" "$TARGET:refs/heads/dev" 2>&1 | tee "$E/publication.log"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/dev:refs/remotes/origin/dev
[[ "$(git rev-parse origin/main)" == "$TARGET" && "$(git rev-parse origin/dev)" == "$TARGET" ]] || fail "Canonical publication mismatch"
printf '%s\n' "$TARGET" > "$E/canonical-sha"
flock -u 9
# Existing publisher repeats restart checks and public build identity checks.
bash scripts/deploy.sh 2>&1 | tee "$E/deploy.log"
[[ "$(backend_sha)" == "$TARGET" ]] || fail "Backend not on published target"
[[ "$(git rev-parse HEAD)" == "$TARGET" ]] || fail "Checkout not on published target"
python3 scripts/sterling_release.py verify --sha "$TARGET" | tee "$E/public-verify.log"
safety
echo "MAINTENANCE_RELEASE_VERIFIED=$TARGET"
echo "LIVE_ENTRY_REMAINS_BLOCKED"
echo "PCR_PROVIDER_GRANTS_NOT_PROVISIONED_BY_THIS_RELEASE"
echo "ACTUAL_MARKET_QUALIFICATION_PENDING"
echo "EVIDENCE=$E"
