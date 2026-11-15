#!/usr/bin/env bash
# Immutable, reviewed login-only web gateway release against the existing
# 5cdf0498 backend. Stops/restarts only sterling-web.service; backend is never
# modified, restarted, or authorized for live execution.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "$(git rev-parse --show-toplevel)"
ROOT="$PWD"
BASE_SHA='5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4'
WORKSPACE_SHA='c507af929cb5f1374a7264ab7232dc8ef82ac190'
REF='refs/remotes/origin/release/security-login-only-service-identity-20261115'
TARGET="${1:-}"
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || fail 'usage: reviewed installer <40-character target SHA>'
# Fetch only the compatible release ref; no local main merge or checkout.
git fetch --no-tags origin \
  'refs/heads/release/security-login-only-service-identity-20261115:refs/remotes/origin/release/security-login-only-service-identity-20261115'
[[ "$(git rev-parse --verify "$REF^{commit}")" == "$TARGET" ]] || fail 'compatible release branch changed or target SHA mismatched'
[[ "$(git branch --show-current)" == main ]] || fail 'local checkout is not on main'
git diff --quiet HEAD -- || fail 'tracked working tree is already modified'
git diff --cached --quiet || fail 'index is already modified'
[[ -f backend/.env && ! -L backend/.env ]] || fail 'backend environment file is not a regular file'
[[ -f scripts/serve_frontend.mjs && ! -L scripts/serve_frontend.mjs ]] || fail 'gateway source is not a regular file'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || fail 'backend supervisor inactive'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || fail 'web supervisor inactive'
BACKEND_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
WEB_PID="$(systemctl --user show sterling-web.service -p MainPID --value)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ && "$WEB_PID" =~ ^[1-9][0-9]*$ ]] || fail 'service PID unknown'
# Execute the validator from the verified immutable ref, not the host checkout.
SERVICE_VALIDATOR="$(git show "$TARGET:scripts/validate_web_service_identity.py")" || fail 'reviewed service validator missing'
validate_service(){ python3 -c "$SERVICE_VALIDATOR" "$ROOT" "$@"; }
WEB_ARGS="$(validate_service)" || fail 'unrecognized reviewed web manager service identity'
# Prove the named host belongs to this same local supervisor before touching
# its release routing. No Cloudflare access tokens are printed or modified.
STATUS="$(./sterling.sh status)" || fail 'web supervisor status unavailable'
STATUS_JSON="$STATUS" ROOT="$ROOT" WEB_PID="$WEB_PID" python3 - <<'PYHOST_IDENTITY' || fail 'unverified Cloudflare tunnel/service ownership'
import json,os,pathlib,sys
from urllib.parse import urlsplit
try:
  status=json.loads(os.environ['STATUS_JSON'])
  if status.get('mode')!='named' or not status.get('manager_running') or not status.get('gateway_running'):
    sys.exit(2)
  if status.get('manager_pid')!=int(os.environ['WEB_PID']):sys.exit(2)
  domain=urlsplit(status.get('cloudflare_url','')).hostname
  if domain!='www.sterlinghq.me':sys.exit(2)
  config={}
  for line in (pathlib.Path(os.environ['ROOT'])/'backend/.env').read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep:config[key.strip()]=value.strip().strip('"\'')
  if urlsplit(config.get('STERLING_CLOUDFLARE_HOSTNAME','')).hostname!=domain:sys.exit(2)
except (OSError,ValueError,TypeError):sys.exit(2)
PYHOST_IDENTITY
DISK_KIB="$(df -Pk "$ROOT" | awk 'NR==2{print $4}')"
[[ "$DISK_KIB" =~ ^[0-9]+$ ]] && (( DISK_KIB >= 2097152 )) || fail 'under 2 GiB free; do not pressure broker persistence'

read_backend_sha(){ python3 - <<'PY'
import json,re,urllib.request
with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=6) as r:
    sha=json.load(r).get('backend_sha','')
if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{40}',sha):
    raise SystemExit(2)
print(sha)
PY
}
BACKEND_SHA="$(read_backend_sha)" || fail 'backend revision proof unavailable'
[[ "$BACKEND_SHA" == "$BASE_SHA" ]] || fail "running backend ${BACKEND_SHA:0:12} is not certified baseline ${BASE_SHA:0:12}"
# Avoid leaving newer backend source on disk for an unrelated watchdog restart.
while IFS= read -r backend_path; do
  case "$backend_path" in backend/tests/*) ;; *) fail "checked-out backend source changed: $backend_path";; esac
done < <(git diff --name-only "$BASE_SHA" HEAD -- backend)
[[ "$(git hash-object scripts/serve_frontend.mjs)" == "$(git rev-parse "$BASE_SHA:scripts/serve_frontend.mjs")" ]] || fail 'gateway source differs from certified baseline'
# Active public release must be a known older immutable baseline. This is an
# upgrade, never an implicit downgrade of a newer UI.
PUBLISHED="$(readlink -f .runtime/stack/published 2>/dev/null)" || fail 'published pointer unavailable'
case "$PUBLISHED" in
  "$ROOT/.runtime/stack/releases/$BASE_SHA") PUBLISHED_SHA="$BASE_SHA";;
  "$ROOT/.runtime/stack/releases/$WORKSPACE_SHA") PUBLISHED_SHA="$WORKSPACE_SHA";;
  *) fail 'published release is not an explicitly reviewed baseline';;
esac
git merge-base --is-ancestor "$PUBLISHED_SHA" "$TARGET" || fail 'release does not retain current published history'
# Retain the exact two-file workspace-settings fix already published on this
# host. These are presentation-only blobs; no transport or backend exemptions.
git diff --quiet "$WORKSPACE_SHA" "$TARGET" -- frontend/src/components/kite/AppearanceSettings.tsx \
  frontend/src/appearance/appearance.test.tsx || fail 'target does not preserve reviewed workspace settings fix'
[[ -f "$PUBLISHED/index.html" ]] || fail 'existing published release invalid'

git merge-base --is-ancestor "$BASE_SHA" "$TARGET" || fail 'release does not descend from certified backend'
# Everything under backend/app and the critical browser API contract stays
# identical to the running baseline. Only reviewed offline tests may change.
git diff --quiet "$BASE_SHA" "$TARGET" -- backend/app backend/main.py backend/requirements.txt \
  frontend/src/utils/api.ts frontend/vite.config.ts \
  frontend/buildBackendFingerprint.ts frontend/src/appearance/preferences.ts || fail 'target changes a backend or critical client contract'
for entry in scripts/serve_frontend.mjs scripts/navigation_session.mjs scripts/release_probe_auth.mjs scripts/release_probe.py scripts/sterling_stack.py scripts/stage_immutable_ui.py; do
  git cat-file -e "$TARGET:$entry" || fail "missing required immutable source: $entry"
done
while IFS= read -r backend_path; do
  case "$backend_path" in backend/tests/*) ;; *) fail "compatible release changed backend source: $backend_path";; esac
done < <(git diff --name-only "$BASE_SHA" "$TARGET" -- backend)
for entry in scripts/public_static_asset.mjs scripts/serve_release_alias.mjs; do
  [[ "$(git rev-parse "$BASE_SHA:$entry")" == "$(git rev-parse "$TARGET:$entry")" ]] || fail "other web component changed: $entry"
  [[ "$(git hash-object "$entry")" == "$(git rev-parse "$BASE_SHA:$entry")" ]] || fail "installed web helper is not baseline: $entry"
done
for entry in navigation_session.mjs release_probe_auth.mjs release_probe.py; do
  if [[ -e "scripts/$entry" || -L "scripts/$entry" ]]; then
    [[ ! -L "scripts/$entry" && -f "scripts/$entry" &&
      "$(git hash-object "scripts/$entry")" == "$(git rev-parse "$TARGET:scripts/$entry")" ]] ||
      fail "unrecognized existing gateway helper: $entry"
  fi
done

# First stage the full immutable frontend in isolation. This never affects the
# live pointer, trading engine, active gateway or Cloudflare tunnel.
STAGER="$(mktemp "$ROOT/scripts/.security-stage-XXXXXXXX.py")"
trap 'rm -f -- "$STAGER"' EXIT
git show "$TARGET:scripts/stage_immutable_ui.py" > "$STAGER"
[[ "$(git hash-object "$STAGER")" == "$(git rev-parse "$TARGET:scripts/stage_immutable_ui.py")" ]] || fail 'stager hash mismatch'
python3 "$STAGER" "$TARGET" "$REF" || fail 'frontend stage failed; old public release remains live'
rm -f -- "$STAGER"
trap - EXIT
TARGET_SHA="$TARGET" python3 - <<'PY' || fail 'staged release identity is not verified'
import json,os,pathlib,sys
sha=os.environ['TARGET_SHA'];root=pathlib.Path('.runtime/stack/releases')/sha
if root.is_symlink() or not (root/'index.html').is_file():sys.exit(2)
for filename,key in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
    f=root/filename
    if f.is_symlink() or not f.is_file() or json.loads(f.read_text()).get(key)!=sha:sys.exit(2)
PY

ROLLBACK="$(mktemp -d "$ROOT/.runtime/stack/.security-rollback-XXXXXXXX")"
chmod 700 "$ROLLBACK"
cp -p backend/.env "$ROLLBACK/env"
for entry in serve_frontend.mjs navigation_session.mjs release_probe_auth.mjs release_probe.py; do
  if [[ -f "scripts/$entry" ]]; then
    cp -p "scripts/$entry" "$ROLLBACK/$entry"
  elif [[ -e "scripts/$entry" || -L "scripts/$entry" ]]; then
    fail "unsafe preexisting gateway file: $entry"
  fi
done
DROP_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
DROP="$DROP_DIR/zzzzzzzzzz-reviewed-login-only.conf"
mkdir -p "$DROP_DIR"
[[ ! -L "$DROP_DIR" && ! -L "$DROP" ]] || fail 'untrusted web drop-in path'
if [[ -e "$DROP" ]]; then
  [[ -f "$DROP" ]] || fail 'existing web drop-in is not regular'
  grep -qx '# Sterling reviewed login-only web release' "$DROP" || fail 'operator-owned web drop-in; refusing overwrite'
  cp -p "$DROP" "$ROLLBACK/dropin"
fi
CHANGED=0
WEB_RESTARTED=0
LOCAL_PROTECTED=0
SUCCESS=0
rollback(){
  rc=$?
  trap - EXIT
  if (( rc != 0 && CHANGED == 1 && LOCAL_PROTECTED == 0 )); then
    echo 'Web-only security activation failed; restoring previous gateway and publisher configuration.' >&2
    cp -p "$ROLLBACK/env" backend/.env || true
    for entry in serve_frontend.mjs navigation_session.mjs release_probe_auth.mjs release_probe.py; do
      if [[ -f "$ROLLBACK/$entry" ]]; then cp -p "$ROLLBACK/$entry" "scripts/$entry" || true
      else rm -f -- "scripts/$entry" || true
      fi
    done
    if [[ -f "$ROLLBACK/dropin" ]]; then cp -p "$ROLLBACK/dropin" "$DROP" || true
    else rm -f -- "$DROP" || true
    fi
    # Revert the public presentation pointer only if it is exactly our new
    # staged release. Never change unknown or concurrently promoted releases.
    published="$(readlink -f .runtime/stack/published 2>/dev/null || true)"
    if [[ "$published" == "$ROOT/.runtime/stack/releases/$TARGET" ]]; then
      ln -s "$PUBLISHED" .runtime/stack/published.security-rollback
      mv -Tf .runtime/stack/published.security-rollback .runtime/stack/published
    fi
    systemctl --user daemon-reload || true
    if (( WEB_RESTARTED == 1 )); then systemctl --user restart sterling-web.service || true; fi
  fi
  if (( rc != 0 && LOCAL_PROTECTED == 1 )); then
    echo 'Local security boundary verified; leaving guarded gateway active despite unverified public edge.' >&2
    echo 'Public publication is NOT CERTIFIED; inspect Cloudflare and host logs.' >&2
  fi
  if (( rc == 0 && SUCCESS == 1 )); then echo "Security rollback evidence: $ROLLBACK";
  else echo "Check recovery evidence: $ROLLBACK" >&2; fi
  exit "$rc"
}
trap rollback EXIT

[[ "$(validate_service)" == "$WEB_ARGS" ]] || fail 'web service changed during staging'
[[ "$(systemctl --user show sterling-web.service -p MainPID --value)" == "$WEB_PID" ]] || fail 'web manager changed during staging'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || fail 'backend changed during staging'
[[ "$(read_backend_sha)" == "$BACKEND_SHA" ]] || fail 'backend revision changed during staging'

# Install exact audited Git-blobs; never write or reload backend Python.
CHANGED=1
for entry in serve_frontend.mjs navigation_session.mjs release_probe_auth.mjs release_probe.py; do
  tmp="$(mktemp "$ROOT/scripts/.reviewed-gateway-XXXXXXXX")"
  git show "$TARGET:scripts/$entry" > "$tmp"
  [[ "$(git hash-object "$tmp")" == "$(git rev-parse "$TARGET:scripts/$entry")" ]] || fail "reviewed source mismatch: $entry"
  chmod 600 "$tmp"
  mv -f "$tmp" "scripts/$entry"
done
MANAGER="$ROOT/scripts/.sterling-web-$TARGET.py"
if [[ -e "$MANAGER" || -L "$MANAGER" ]]; then
  [[ -f "$MANAGER" && ! -L "$MANAGER" ]] || fail 'unsafe existing pinned manager'
else
  tmp="$(mktemp "$ROOT/scripts/.reviewed-manager-XXXXXXXX.py")"
  git show "$TARGET:scripts/sterling_stack.py" > "$tmp"
  chmod 600 "$tmp"
  mv -n "$tmp" "$MANAGER"
fi
[[ "$(git hash-object "$MANAGER")" == "$(git rev-parse "$TARGET:scripts/sterling_stack.py")" ]] || fail 'pinned web manager source mismatch'
python3 -m py_compile "$MANAGER" || fail 'pinned manager Python syntax invalid'

# Rewrite only the two presentation enrollment variables. Secrets and all
# other backend environment settings remain untouched.
REF_NAME="$REF" python3 - <<'PY'
import os,pathlib,tempfile
file=pathlib.Path('backend/.env');lines=file.read_text().splitlines(keepends=True)
updates={'STERLING_PUBLISH_REF':os.environ['REF_NAME'],'STERLING_PUBLISH_FETCH':'0'}
seen=set();result=[]
for line in lines:
  key,sep,_=line.partition('=');key=key.strip()
  if sep and key in updates:
    if key not in seen:result.append(f'{key}={updates[key]}\n');seen.add(key)
  else:result.append(line)
for key,val in updates.items():
  if key not in seen:result.append(f'{key}={val}\n')
fd,name=tempfile.mkstemp(dir=file.parent,prefix='.sterling-web-security-env-',text=True)
try:
  os.fchmod(fd,file.stat().st_mode & 0o777)
  with os.fdopen(fd,'w') as output:output.writelines(result)
  os.replace(name,file)
finally:
  if os.path.exists(name):os.unlink(name)
PY
DROP_TMP="$(mktemp "$DROP_DIR/.reviewed-login-XXXXXXXX.conf")"
{
  echo '# Sterling reviewed login-only web release'
  echo '[Service]'
  echo 'ExecStart='
  printf 'ExecStart=%s/backend/.venv/bin/python %s %s\n' "$ROOT" "$MANAGER" "$WEB_ARGS"
} > "$DROP_TMP"
chmod 600 "$DROP_TMP"
mv -f "$DROP_TMP" "$DROP"
systemctl --user daemon-reload
validate_service --target "$TARGET" --expected-args "$WEB_ARGS" --loaded-only >/dev/null || fail 'reviewed web-only ExecStart not active'

WEB_RESTARTED=1
systemctl --user restart sterling-web.service || fail 'reviewed web gateway restart failed'
validate_service --target "$TARGET" --expected-args "$WEB_ARGS" >/dev/null || fail 'running reviewed web service identity differs'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || fail 'backend PID changed during web-only rollout'

# The supervisor first starts the guarded gateway, then asynchronously proves
# compatibility and publishes the already staged immutable frontend. Probe
# both localhost and Cloudflare; never infer publication from Git or service PID.
verify_url(){
  local url="$1" expected="$TARGET" login_status admin_status build_status
  local file="$ROLLBACK/login-$(echo "$url"|tr '/:' '___').html"
  login_status="$(curl -sS --max-time 6 -o "$file" -w '%{http_code}' "$url/login" 2>/dev/null || true)"
  [[ "$login_status" == 200 ]] || return 1
  grep -q 'id="password-form"' "$file" || return 1
  admin_status="$(curl -sS --max-time 6 -o /dev/null -w '%{http_code}' "$url/administration" 2>/dev/null || true)"
  build_status="$(curl -sS --max-time 6 -o /dev/null -w '%{http_code}' "$url/sterling-build.json" 2>/dev/null || true)"
  [[ "$admin_status" == 302 && "$build_status" == 404 ]] || return 1
  # Probe a genuine asset from the staged build, not a fictional path.
  local asset asset_status
  asset="$(find "$ROOT/.runtime/stack/releases/$TARGET/assets" -maxdepth 1 -type f -name '*.js' -printf '%f\n' -quit 2>/dev/null)"
  [[ -n "$asset" ]] || return 1
  asset_status="$(curl -sS --max-time 6 -o /dev/null -w '%{http_code}' "$url/assets/$asset" 2>/dev/null || true)"
  [[ "$asset_status" == 404 ]] || return 1
  # Only the scoped 0600 HMAC unlocks exact SHA; never expose it anonymously.
  TARGET_SHA="$expected" WEB_URL="$url" python3 - <<'PYRELEASE_HEALTH'
import json,os,sys,urllib.request
from scripts.release_probe import probe_headers
url=os.environ['WEB_URL']+'/__sterling_web_health'
request=urllib.request.Request(url,headers=probe_headers(url))
try:
 with urllib.request.urlopen(request,timeout=7) as response:value=json.load(response)
except (OSError,ValueError):sys.exit(2)
if value.get('release_commit')!=os.environ['TARGET_SHA']:sys.exit(2)
PYRELEASE_HEALTH
}
for ((i=1;i<=45;i++)); do
  [[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || fail 'backend supervisor PID changed'
  if verify_url 'http://127.0.0.1:5180'; then
    LOCAL_PROTECTED=1
    if verify_url 'https://www.sterlinghq.me'; then
      [[ "$(read_backend_sha)" == "$BACKEND_SHA" ]] || fail 'backend revision changed during rollout'
      SUCCESS=1
      echo "VERIFIED: public and local login-only security release $TARGET"
      echo 'VERIFIED: private document redirects and anonymous build metadata denied'
      echo "VERIFIED: broker backend PID $BACKEND_PID unchanged"
      exit 0
    fi
  fi
  sleep 2
done
fail 'public or local login-only release not verified; see recovery status in installer output'
