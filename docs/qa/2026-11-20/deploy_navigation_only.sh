#!/usr/bin/env bash
# One-shot SterlingHQ navigation release from the ACTUAL published parent.
# No backend restart, broker calls, trading-guard changes, or force-push.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "$(git rev-parse --show-toplevel)"
fail(){ echo "BLOCKED: $*" >&2; exit 2; }
TARGET="$1"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || fail 'invalid release SHA'
PUBLISHED=088133fab595cd6b4c2c6bbae1500bc5d3bfff91
BACKEND=da35478086d324173b2033c01e79681c234f8845
RUNNER=d15e8fab5244da7848d999e59f067474531f9e0a
SOURCE_BRANCH=release/navigation-on-published-20261120
ACTIVE_BRANCH=release/mobile-releases-navigation-compatible-backend-da354780-20261120
SOURCE_REF=refs/remotes/origin/release/navigation-on-published-20261120
ACTIVE_REF=refs/remotes/origin/release/mobile-releases-navigation-compatible-backend-da354780-20261120

git fetch --no-tags origin "refs/heads/$SOURCE_BRANCH:$SOURCE_REF"
[[ "$(git rev-parse "$SOURCE_REF")" == "$TARGET" ]] || fail 'candidate SHA changed'
git fetch --no-tags origin "refs/heads/$ACTIVE_BRANCH:$ACTIVE_REF"
[[ "$(git rev-parse "$ACTIVE_REF")" == "$PUBLISHED" ]] || fail 'active release branch moved unexpectedly'
git merge-base --is-ancestor "$PUBLISHED" "$TARGET" || fail 'candidate is not a descendant of the live frontend'
test -z "$(git diff --name-only "$BACKEND" "$TARGET" -- backend)" || fail 'backend files changed'
for file in frontend/vite.config.ts frontend/buildBackendFingerprint.ts frontend/src/utils/api.ts frontend/src/appearance/preferences.ts scripts/sterling_stack.py scripts/serve_frontend.mjs; do
  [[ "$(git rev-parse "$BACKEND:$file")" == "$(git rev-parse "$TARGET:$file")" ]] || fail "protected runtime contract changed: $file"
done
while IFS= read -r path; do
  case "$path" in frontend/*|docs/*|.github/*) ;; *) fail "unexpected runtime file: $path";; esac
done < <(git diff --name-only "$BACKEND" "$TARGET")
[[ "$(systemctl --user is-active sterling-backend.service)" == active ]] || fail 'backend service not active'
[[ "$(systemctl --user is-active sterling-web.service)" == active ]] || fail 'web service not active'
[[ -L .runtime/stack/published ]] || fail 'no trusted active immutable release'
[[ "$(basename "$(readlink -f .runtime/stack/published)")" == "$PUBLISHED" ]] || fail 'live frontend changed; rebuild on actual release'
FREE="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE>=2097152 )) || fail 'less than 2GiB available'

echo '=== BEFORE: LIVE BACKEND, REF AND PUBLIC IDENTITY ==='
PRE_STATUS="$(./sterling.sh status)" || fail 'cannot read production status'
PRE_STATUS="$PRE_STATUS" python3 - "$BACKEND" "$ACTIVE_REF" "$PUBLISHED" <<'PY'
import json,os,sys
s=json.loads(os.environ['PRE_STATUS'])
backend,ref,published=sys.argv[1:]
required={
 'backend_runtime_sha':backend,
 'release_ref':ref,
 'local_release_commit':published,
 'cloudflare_release_commit':published,
}
bad={k:(s.get(k),v) for k,v in required.items() if s.get(k)!=v}
if bad or s.get('manager_running') is not True or s.get('gateway_running') is not True:
 print('BLOCKED: running Sterling status changed:',bad)
 sys.exit(2)
print('LIVE_BASELINE_VERIFIED='+published)
PY

echo '=== EXACT-CANDIDATE FRONTEND BUILD + NAVIGATION ACCEPTANCE ==='
git fetch --no-tags origin refs/heads/fix/mobile-utility-navigation-shell-20261120:refs/remotes/origin/fix/mobile-utility-navigation-shell-20261120
git show "$RUNNER:scripts/verify_mobile_utility_navigation.sh" | bash -s -- "$TARGET" || fail 'exact-head source acceptance failed; no publication'

echo '=== STAGE IMMUTABLE UI WITHOUT TOUCHING RUNNING RELEASE ==='
STAGE="$(mktemp "$PWD/scripts/.nav-stage-XXXXXXXX.py")"
MANAGER="$(mktemp "$PWD/scripts/.nav-manager-XXXXXXXX.py")"
trap 'rm -f "$STAGE" "$MANAGER"' EXIT
git show "$TARGET:scripts/stage_immutable_ui.py" > "$STAGE"
git show "$TARGET:scripts/sterling_stack.py" > "$MANAGER"
[[ -s "$STAGE" && -s "$MANAGER" ]] || fail 'release stage or manager unavailable'
python3 "$STAGE" "$TARGET" "$SOURCE_REF" || fail 'immutable staging did not complete'

echo '=== INDEPENDENT RUNTIME SOURCE/CONTRACT COMPATIBILITY PROOF ==='
python3 - "$MANAGER" "$TARGET" "$BACKEND" <<'PY'
import importlib.util,sys
path,target,backend=sys.argv[1:]
spec=importlib.util.spec_from_file_location('sterling_pinned_publisher',path)
if spec is None or spec.loader is None: raise SystemExit('BLOCKED: no pinned publisher loader')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
if m.backend_runtime_sha()!=backend: raise SystemExit('BLOCKED: backend changed during release')
if m.backend_ui_skew(target,backend)!='backend_older' or not m.frontend_only_release_compatible(target,backend):
 raise SystemExit('BLOCKED: runtime compatibility proof failed; existing public release unchanged')
print('SOURCE_CONTRACT_COMPATIBILITY_PASS='+target)
PY

echo '=== ADVANCE EXISTING COMPATIBLE UI RELEASE BRANCH (FAST-FORWARD ONLY) ==='
[[ "$(git rev-parse "$ACTIVE_REF")" == "$PUBLISHED" ]] || fail 'active release ref moved before publish'
git push origin "$TARGET:refs/heads/$ACTIVE_BRANCH" || fail 'remote fast-forward push rejected; public release unchanged'
git fetch --no-tags origin "refs/heads/$ACTIVE_BRANCH:$ACTIVE_REF"
[[ "$(git rev-parse "$ACTIVE_REF")" == "$TARGET" ]] || fail 'active publisher ref did not advance'
echo '=== EXISTING WEB MANAGER WILL PUBLISH ITS PINNED REF; NO SERVICE RESTART ==='
for attempt in $(seq 1 24); do
  CURRENT="$(./sterling.sh status 2>/dev/null)" || CURRENT='{}'
  if CURRENT="$CURRENT" python3 - "$BACKEND" "$ACTIVE_REF" "$TARGET" <<'PY'
import json,os,sys
s=json.loads(os.environ['CURRENT'])
backend,ref,target=sys.argv[1:]
ok=(s.get('backend_runtime_sha')==backend and s.get('release_ref')==ref and
    s.get('local_release_commit')==target and
    s.get('cloudflare_release_commit')==target and
    s.get('backend_process_verified') is True and
    s.get('manager_running') is True and s.get('gateway_running') is True)
sys.exit(0 if ok else 1)
PY
  then
    echo "DEPLOYED_AND_PUBLICLY_VERIFIED=$TARGET"
    exit 0
  fi
  sleep 5
done
./sterling.sh status || true
fail 'publication did not verify on local AND Cloudflare; inspect web manager; do not alter broker safeguards'
