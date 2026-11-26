#!/usr/bin/env bash
# Guarded SterlingHQ UI publication on the currently running backend-compatible release.
# Do not run against another machine or use to authorize live trading.
set -Eeuo pipefail
umask 077
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
[[ "$ROOT" == "$HOME/Sterling" ]] || { echo 'BLOCKED: unexpected checkout'; exit 2; }
BASE=d17686d2f080fa7b0b015ca7d056bb02b66bf84c
TARGET=a285a5361bb686a9c1ef2908280aaea85b7ea82b
BACKEND=da35478086d324173b2033c01e79681c234f8845
ACTIVE=release/mobile-releases-navigation-compatible-backend-da354780-20261120
SOURCE=release/navigation-regression-followup-da354780-20261121
ACTIVE_REF="refs/remotes/origin/$ACTIVE"
SOURCE_REF="refs/remotes/origin/$SOURCE"
PY="$ROOT/backend/.venv/bin/python"
[[ -x "$PY" ]] || PY="$(command -v python3)"
abort(){ echo "BLOCKED: $*" >&2; exit 2; }
space(){
  FREE="$(df -Pk "$ROOT" | awk 'NR==2{print $4}')"
  [[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 2097152 )) || abort 'disk reserve below 2 GiB'
}
safe_env(){
  env -i HOME="$HOME" PATH="$PATH" USER="$(id -un)" LANG=C.UTF-8 \
    STERLING_BUILD_SHA="$TARGET" VITE_API_BASE_URL= "$@"
}
source_gate(){
  "$PY" - "$BASE" "$TARGET" "$BACKEND" <<'PYCODE'
import subprocess,sys
base,target,backend=sys.argv[1:]
def git(*args):
    return subprocess.check_output(('git',)+args,text=True).strip()
def must(ok,description):
    if not ok: raise SystemExit('BLOCKED: '+description)
must(subprocess.run(('git','merge-base','--is-ancestor',base,target)).returncode==0,
     'candidate is not an active-release descendant')
for folder in ('backend','scripts'):
    tree={git('rev-parse',f'{sha}:{folder}') for sha in (backend,base,target)}
    must(len(tree)==1,'protected source changed: '+folder)
for path in ('frontend/vite.config.ts','frontend/buildBackendFingerprint.ts',
             'frontend/src/utils/api.ts','frontend/src/appearance/preferences.ts'):
    must(git('rev-parse',f'{backend}:{path}')==git('rev-parse',f'{target}:{path}'),
         'protected integration contract changed: '+path)
paths=subprocess.check_output(('git','diff','--name-only','-z',base,target)).split(b'\0')
must(all(p.startswith(b'frontend/') for p in paths if p),
     'release has non-frontend changes')
print('SOURCE_PROOF_PASS')
PYCODE
}
status_gate(){
  STATUS="$(./sterling.sh status)" || abort 'status unavailable'
  STATUS_JSON="$STATUS" EXPECTED="$1" BASELINE_IDS="$BASELINE_IDS" \
    "$PY" - "$BACKEND" "$ACTIVE_REF" <<'PYCODE'
import json,os,sys
s=json.loads(os.environ['STATUS_JSON'])
backend,ref=sys.argv[1:]
for key,value in dict(backend_runtime_sha=backend,release_ref=ref,
                      release_commit=os.environ['EXPECTED'],
                      local_release_commit=os.environ['EXPECTED'],
                      dev_release_commit=os.environ['EXPECTED'],
                      cloudflare_release_commit=os.environ['EXPECTED']).items():
    if s.get(key)!=value: raise SystemExit('BLOCKED: mismatch '+key)
if s.get('phase')!='ready' or s.get('release_auto_fetch') is not False:
    raise SystemExit('BLOCKED: wrong presentation manager mode')
if s.get('url_consistency')!='consistent' or s.get('public_ready',{}).get('cloudflare') is not True:
    raise SystemExit('BLOCKED: public identity not verified')
for field in ('manager_running','gateway_running','backend_ready','backend_process_verified'):
    if s.get(field) is not True: raise SystemExit('BLOCKED: '+field)
pids=s.get('backend_listener_pids') or []
child=(s.get('children') or {}).get('cloudflare')
if len(pids)!=1 or any(type(n)!=int or n<=1 for n in (s.get('manager_pid'),pids[0],child)):
    raise SystemExit('BLOCKED: process identity unknown')
ids=':'.join(map(str,(s['manager_pid'],pids[0],child)))
if os.environ['BASELINE_IDS'] and os.environ['BASELINE_IDS']!=ids:
    raise SystemExit('BLOCKED: manager, backend or tunnel restarted')
print(ids)
PYCODE
}
echo '=== SOURCE AND RUNTIME PREFLIGHT ==='
space
git fetch --no-tags origin "refs/heads/$ACTIVE:$ACTIVE_REF" \
  "refs/heads/$SOURCE:$SOURCE_REF" || abort 'fetch failed'
[[ "$(git rev-parse "$ACTIVE_REF")" == "$BASE" ]] || abort 'active branch changed'
[[ "$(git rev-parse "$SOURCE_REF")" == "$TARGET" ]] || abort 'candidate branch changed'
source_gate
BASELINE_IDS=''
BASELINE_IDS="$(status_gate "$BASE")" || abort 'live state mismatch'
echo "CURRENT_PUBLIC_RELEASE=$BASE"
echo "TARGET_RELEASE=$TARGET"

echo '=== ISOLATED EXACT-SHA ACCEPTANCE ==='
TMP="$(mktemp -d /tmp/sterling-nav-acceptance-XXXXXXXX)"
STAGER=''
cleanup(){
  cd "$ROOT" || true
  git worktree remove --force "$TMP/source" >/dev/null 2>&1 || true
  [[ -z "$STAGER" ]] || rm -f -- "$STAGER"
  rm -rf -- "$TMP"
}
trap cleanup EXIT
git worktree add --detach "$TMP/source" "$TARGET" || abort 'worktree failure'
[[ "$(git -C "$TMP/source" rev-parse HEAD)" == "$TARGET" ]] || abort 'worktree mismatch'
cd "$TMP/source/frontend"
space
safe_env npm ci --no-audit --no-fund || abort 'npm ci failed'
safe_env npm run build || abort 'frontend build failed'
safe_env npx --no-install vitest run \
  src/components/kite/__tests__/ClassicMobileNavigation.test.tsx \
  src/components/kite/__tests__/ProfileMenu.stellar.test.tsx \
  src/components/kite/__tests__/KiteExpandableSheet.test.tsx \
  src/components/navigation/MobileSheetPanel.test.tsx \
  src/components/stellar/__tests__/StellarAppShell.test.tsx \
  src/components/kite/__tests__/KiteSidebarNavigation.test.tsx \
  src/components/kite/__tests__/VisibleShortcutsSettings.test.tsx \
  src/components/navigation/LegacyWorkspaceNavigation.test.tsx \
  src/hooks/useMobileBackLayer.test.tsx \
  src/pages/__tests__/WorkspaceRouter.test.tsx \
  src/pages/__tests__/SimpleTerminal.tv.test.tsx || abort 'unit acceptance failed'
safe_env npx --no-install playwright test \
  --config=playwright.sterling-v3.config.ts --project=chromium \
  e2e/mobile-overlays-pr-report.spec.ts || abort 'offline browser acceptance failed'
echo "EXACT_SHA_ACCEPTANCE_PASS=$TARGET"
cd "$ROOT"
git worktree remove --force "$TMP/source" || abort 'worktree cleanup failed'
space

echo '=== STAGE IMMUTABLE ASSETS (NO PUBLIC SWITCH) ==='
STAGER="$(mktemp "$ROOT/scripts/.sterling-nav-stager-XXXXXXXX.py")"
git show "$TARGET:scripts/stage_immutable_ui.py" > "$STAGER"
[[ -s "$STAGER" ]] || abort 'staging script unavailable'
"$PY" "$STAGER" "$TARGET" "$SOURCE_REF" || abort 'staging failed'
status_gate "$BASE" >/dev/null || abort 'live runtime changed while staging'
source_gate

echo '=== FAST FORWARD PINNED PRESENTATION BRANCH ==='
REMOTE="$(git ls-remote --heads origin "refs/heads/$ACTIVE" | awk '{print $1}')"
[[ "$REMOTE" == "$BASE" ]] || abort 'remote head moved'
git push origin "$TARGET:refs/heads/$ACTIVE" || abort 'non-fast-forward or push rejected'
git fetch --no-tags origin "refs/heads/$ACTIVE:$ACTIVE_REF" ||
  abort 'remote advanced but tracking ref not refreshed'
[[ "$(git rev-parse "$ACTIVE_REF")" == "$TARGET" ]] || abort 'post-push ref mismatch'
[[ ! -L .runtime/stack/trigger-fetch ]] || abort 'unsafe publisher trigger'
touch .runtime/stack/trigger-fetch

echo '=== VERIFY LOCAL / DEV / PUBLIC SHA PARITY ==='
for attempt in $(seq 1 30); do
  if status_gate "$TARGET" >/dev/null 2>&1; then
    echo "DEPLOYED_AND_PUBLICLY_VERIFIED=$TARGET"
    echo "BACKEND_UNCHANGED=$BACKEND"
    ./sterling.sh urls
    exit 0
  fi
  sleep 5
done
./sterling.sh status || true
abort 'publication not verified; inspect manager logs, do not restart backend'
