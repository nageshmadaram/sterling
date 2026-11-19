#!/usr/bin/env bash
# One-shot UI-only deployment of validated PR #740 presentation, no broker restart.
# Operator requested optional independent-review waiver; hard safety checks stay.
set -Eeuo pipefail
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat

FROM=9bf8094194224e9828ccd3c13a3407c83dc60ac0
TARGET=1fc9597e1996c7ddc257bef2c84b92360052f9ca
BACKEND=da35478086d324173b2033c01e79681c234f8845
PR_HEAD=8297ccaec7fcd638e5e844f8c342c730f0b69b2f
STAGER_SOURCE=6f8f157edb1bf697f43766c8d3658ed0c5f94db9
RELEASE=release/simple-deployment-ui-compatible-backend-da354780-20261119
FEATURE=feat/fair-deployment-pr-console-20261119
REF="refs/remotes/origin/$RELEASE"
FEATURE_REF="refs/remotes/origin/$FEATURE"
WEB=https://www.sterlinghq.me
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
cd "$(git rev-parse --show-toplevel)" || fail "Sterling checkout inaccessible"
ROOT="$PWD"
[[ -d .runtime/stack && ! -L .runtime/stack ]] || fail "Trusted runtime state missing"
[[ -f backend/.env && ! -L backend/.env ]] || fail "Trusted backend environment missing"
[[ -d scripts && ! -L scripts ]] || fail "Trusted scripts directory missing"

[[ "$(systemctl --user is-active sterling-web.service)" == active ]] || fail "Web service inactive"
[[ "$(systemctl --user is-active sterling-backend.service)" == active ]] || fail "Broker backend service inactive"
BACKEND_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ ]] || fail "Backend PID not verified"

echo "=== PREFLIGHT: published login + untouched broker ==="
PREFLIGHT="$(./sterling.sh status)" || fail "Manager status unavailable"
PREFLIGHT="$PREFLIGHT" TARGET="$TARGET" FROM="$FROM" BACKEND="$BACKEND" WEB="$WEB" REF="$REF" BACKEND_PID="$BACKEND_PID" python3 - <<'PY' || PRECHECK=$?
import json,os,sys
s=json.loads(os.environ['PREFLIGHT'])
checks={
 'backend_runtime_sha':os.environ['BACKEND'],
 'mode':'named',
 'cloudflare_url':os.environ['WEB'],
}
issues=[k for k,v in checks.items() if s.get(k)!=v]
for key in ('manager_running','gateway_running','backend_ready','backend_process_verified'):
    if s.get(key) is not True:issues.append(key)
if s.get('manager_script_kind') not in ('pinned','canonical'):issues.append('manager_script_kind')
if s.get('release_commit') not in (os.environ['FROM'],os.environ['TARGET']):issues.append('release_commit')
if s.get('release_ref') not in (
  'refs/remotes/origin/release/login-classic-compatible-backend-da354780-20261119',
  os.environ['REF']):issues.append('release_ref')
if s.get('release_commit')==os.environ['TARGET']:
    if (s.get('release_ref')==os.environ['REF'] and s.get('release_auto_fetch') is False
        and s.get('phase')=='ready' and s.get('release_stale') is False
        and all(s.get(k)==os.environ['TARGET'] for k in
           ('local_release_commit','dev_release_commit','cloudflare_release_commit'))
        and s.get('public_ready',{}).get('cloudflare') is True):
        print('ALREADY_DEPLOYED_AND_VERIFIED:',os.environ['TARGET'])
        sys.exit(10)
if issues:
    print('BLOCKED: mismatch in '+', '.join(issues),file=sys.stderr);sys.exit(2)
print('Preflight accepted. Published:',s.get('release_commit'))
PY
PRECHECK="${PRECHECK:-0}"
if [[ "$PRECHECK" == 10 ]]; then exit 0; fi
[[ "$PRECHECK" == 0 ]] || fail "Preflight failed"

echo "=== FETCH PINNED RELEASES ==="
git fetch --no-tags origin \
  "refs/heads/$RELEASE:$REF" \
  "refs/heads/$FEATURE:$FEATURE_REF" ||
  fail "Cannot fetch source commits"
[[ "$(git rev-parse --verify "$REF^{commit}")" == "$TARGET" ]] || fail "Release SHA changed"
[[ "$(git rev-parse --verify "$FEATURE_REF^{commit}")" == "$PR_HEAD" ]] || fail "Validated PR source SHA changed"
git merge-base --is-ancestor "$FROM" "$TARGET" || fail "Release is not a descendant of currently published login"
[[ "$(git rev-parse "$BACKEND:backend")" == "$(git rev-parse "$TARGET:backend")" ]] ||
  fail "Protected backend source differs"
git diff --quiet "$BACKEND" "$TARGET" -- \
  scripts/serve_frontend.mjs frontend/src/utils/api.ts \
  frontend/vite.config.ts frontend/buildBackendFingerprint.ts \
  frontend/src/appearance/preferences.ts ||
  fail "Gateway or frontend API contract changed"
COUNT=0
while IFS= read -r path; do
  [[ "$path" == frontend/* ]] || fail "Unexpected non-frontend change: $path"
  [[ "$(git rev-parse "$TARGET:$path")" == "$(git rev-parse "$PR_HEAD:$path")" ]] ||
    fail "Frontend source differs from validated PR #740: $path"
  COUNT=$((COUNT+1))
done < <(git diff --name-only "$FROM" "$TARGET")
[[ "$COUNT" == 9 ]] || fail "Expected nine validated frontend file changes; found $COUNT"
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] ||
  fail "Backend PID changed during fetch"

STAGER="$(mktemp "$ROOT/scripts/.pr740-stage-XXXXXXXX.py")"
RUNNER="$(mktemp "$ROOT/scripts/.pr740-release-XXXXXXXX.py")"
VALIDATOR="$(mktemp "$ROOT/scripts/.pr740-validator-XXXXXXXX.sh")"
cleanup(){ rm -f -- "$STAGER" "$RUNNER" "$VALIDATOR"; }
trap cleanup EXIT

git show "$PR_HEAD:scripts/validate_deployment_v2.sh" > "$VALIDATOR" ||
  fail "Cannot load exact source-validation helper"
[[ "$(git hash-object "$VALIDATOR")" == "$(git rev-parse "$PR_HEAD:scripts/validate_deployment_v2.sh")" ]] ||
  fail "Validation helper failed SHA check"
echo "=== VALIDATE CURRENT PR HEAD: Python, TypeScript, Vite, Vitest ==="
bash "$VALIDATOR" "$PR_HEAD" || fail "Current release candidate tests failed; no publication"
git show "$STAGER_SOURCE:scripts/stage_immutable_ui.py" > "$STAGER" ||
  fail "Cannot load immutable staging helper"
[[ "$(git hash-object "$STAGER")" == "$(git rev-parse "$STAGER_SOURCE:scripts/stage_immutable_ui.py")" ]] ||
  fail "Staging helper failed SHA check"
git show "$PR_HEAD:scripts/sterling_release.py" > "$RUNNER" ||
  fail "Cannot load exact validated release operator"
[[ "$(git hash-object "$RUNNER")" == "$(git rev-parse "$PR_HEAD:scripts/sterling_release.py")" ]] ||
  fail "Release operator failed SHA check"

echo "=== STAGE IMMUTABLE FRONTEND (no services changed) ==="
python3 "$STAGER" "$TARGET" "$REF" || fail "Isolated staging failed; see .runtime/stack/isolated-stage-build.log"

echo "=== PUBLISH FRONTEND ONLY: web service restart ==="
python3 "$RUNNER" deploy --ref "$REF" --sha "$TARGET" \
  --ci advisory --public best-effort --updates pinned --notify on --yes ||
  fail "UI publication incomplete: inspect .runtime/stack release evidence"

[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] ||
  fail "Backend PID unexpectedly changed; inspect service independently"

echo "=== VERIFY LIVE LOCAL + DEV + CLOUDFLARE ==="
for check in 1 2 3 4 5 6; do
  if TARGET="$TARGET" BACKEND="$BACKEND" REF="$REF" WEB="$WEB" python3 - <<'PY'
import json,os,subprocess,sys
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=15))
except (OSError,ValueError,subprocess.SubprocessError):
    sys.exit(1)
required={
 'phase':'ready','release_ref':os.environ['REF'],'release_auto_fetch':False,
 'release_commit':os.environ['TARGET'],'local_release_commit':os.environ['TARGET'],
 'dev_release_commit':os.environ['TARGET'],'cloudflare_release_commit':os.environ['TARGET'],
 'backend_runtime_sha':os.environ['BACKEND'],'cloudflare_url':os.environ['WEB'],
 'release_stale':False,'gateway_running':True,'backend_ready':True,
 'backend_process_verified':True,'urls_consistent':True,
}
if any(s.get(k)!=v for k,v in required.items()):sys.exit(1)
if s.get('release_error') or s.get('release_failure_reason'):sys.exit(1)
if (s.get('public_ready') or {}).get('cloudflare') is not True:sys.exit(1)
print('DEPLOYED_AND_VERIFIED:',os.environ['TARGET'])
print('PUBLIC:',os.environ['WEB'])
print('BACKEND_UNCHANGED:',os.environ['BACKEND'])
sys.exit(0)
PY
  then
    echo "New PR Report UI is live and exact SHA verified."
    exit 0
  fi
  sleep 3
done
echo "LOCAL_DEPLOY_MAY_BE_ACTIVE; PUBLIC/STATUS VERIFICATION INCOMPLETE" >&2
./sterling.sh status
exit 3
