#!/usr/bin/env bash
# Pinned, fail-closed Sterling web-only presentation rollout. No broker operations.
set -Eeuo pipefail
umask 077
ROOT="$HOME/Sterling"
cd "$ROOT"
BASE='5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4'
OLD='edf56afa0d48b67b02d914d998d54967f1c7911a'
NEW='34097e1973b0ef714395b0b2ca5d57d6da1a46a6'
BRANCH='release/sterling-control-restore-theme-20261115'
REF="refs/remotes/origin/$BRANCH"
EXPECTED_GATEWAY='9b7c941250f6d5ea65283cc00dd6a86d69266755'
EXPECTED_MEDIA='9728a59e7888d2e2fcc4c232266e2ebe039127df'
OLD_DIR="$ROOT/.runtime/stack/releases/$OLD"
NEW_DIR="$ROOT/.runtime/stack/releases/$NEW"
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
be_sha(){ curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live | python3 -c 'import json,sys;d=json.load(sys.stdin);assert d.get("alive") is True;print(d["backend_sha"])'; }
probe(){ EXPECTED="$1" python3 - <<'PY'
import json,os,urllib.request
from scripts.release_probe import probe_headers
sha=os.environ['EXPECTED'];opener=urllib.request.build_opener()
for origin in ('http://127.0.0.1:5180','https://www.sterlinghq.me'):
 url=origin+'/__sterling_web_health'
 with opener.open(urllib.request.Request(url,headers={**probe_headers(url),'User-Agent':'Sterling-Release-Verification/1'}),timeout=10) as r:data=json.load(r)
 assert data.get('ready') is True and data.get('release_commit')==sha,(origin,data)
 print('SIGNED_RELEASE_VERIFIED',origin,sha)
PY
}

printf '\n=== PIN IMMUTABLE SOURCE ===\n'
git fetch --no-tags origin "refs/heads/$BRANCH:$REF"
[[ "$(git rev-parse "$REF")" == "$NEW" ]] || fail 'Reviewed release changed'
[[ "$(git rev-parse HEAD)" == "$BASE" && "$(git branch --show-current)" == main ]] || fail 'Local checkout is not original backend baseline'
[[ "$(git diff --name-only --no-renames HEAD)" == scripts/serve_frontend.mjs ]] || fail 'Unexpected tracked changes; preserving worktree'
git diff --cached --quiet || fail 'Staged changes detected'
[[ "$(git diff --name-only --no-renames "$OLD" "$NEW")" == 'frontend/public/login.html' ]] || fail 'Unexpected release source delta'
[[ "$(git rev-parse "$NEW:scripts/serve_frontend.mjs")" == "$EXPECTED_GATEWAY" ]] || fail 'Target gateway differs'
[[ "$(git rev-parse "$NEW:scripts/media_document_assets.mjs")" == "$EXPECTED_MEDIA" ]] || fail 'Target media helper differs'
for spec in "scripts/serve_frontend.mjs:$EXPECTED_GATEWAY" "scripts/media_document_assets.mjs:$EXPECTED_MEDIA"; do
 file="${spec%%:*}";blob="${spec##*:}"
 [[ -f "$file" && ! -L "$file" && "$(git hash-object "$file")" == "$blob" ]] || fail "Installed reviewed media gateway mismatch: $file"
done
for name in navigation_session.mjs release_probe_auth.mjs release_probe.py; do
 file="scripts/$name"
 [[ -f "$file" && ! -L "$file" && "$(git hash-object "$file")" == "$(git rev-parse "$NEW:$file")" ]] || fail "Security module changed: $file"
done
for name in scripts/public_static_asset.mjs scripts/serve_release_alias.mjs; do
 [[ "$(git hash-object "$name")" == "$(git rev-parse "$BASE:$name")" ]] || fail "Static routing module changed: $name"
done
[[ -f backend/.env && ! -L backend/.env ]] || fail 'Environment file unsafe'
[[ "$(readlink -f .runtime/stack/published)" == "$OLD_DIR" ]] || fail 'Already published or concurrent release: cannot replace'
[[ "$(df -Pk "$ROOT" | awk 'NR==2{print $4}')" =~ ^[0-9]+$ ]] || fail 'Disk status unreadable'
(( $(df -Pk "$ROOT" | awk 'NR==2{print $4}') >= 2097152 )) || fail 'Insufficient 2 GiB free reserve'

printf '\n=== PROVE WEB AND TRADING PROTECTION ===\n'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || fail 'Web service inactive'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || fail 'Backend service inactive'
BE_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
BE_START="$(systemctl --user show sterling-backend.service -p ExecMainStartTimestamp --value)"
WEB_PID="$(systemctl --user show sterling-web.service -p MainPID --value)"
[[ "$BE_PID" =~ ^[1-9][0-9]*$ && "$WEB_PID" =~ ^[1-9][0-9]*$ ]] || fail 'Service PID unavailable'
[[ "$(be_sha)" == "$BASE" ]] || fail 'Running backend differs from baseline'
SAFETY="$(./scripts/sterling-safe-mode status)"
grep -Eq '^SAFE MODE[[:space:]]+ON' <<< "$SAFETY" || fail 'SAFE_MODE disabled'
grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' <<< "$SAFETY" || fail 'HALT disabled'
grep -Eq '^New trades[[:space:]]+BLOCKED' <<< "$SAFETY" || fail 'New orders not blocked'
VALIDATOR="$(git show "$OLD:scripts/validate_web_service_identity.py")"
ARGS="$(python3 -c "$VALIDATOR" "$ROOT" --target "$OLD")" || fail 'Existing web manager identity unverified'
STATUS="$(./sterling.sh status)" || fail 'Web manager status unavailable'
STATUS_JSON="$STATUS" WEB_PID="$WEB_PID" ROOT="$ROOT" python3 - <<'PY' || fail 'Cloudflare ownership is unverified'
import json,os,pathlib
from urllib.parse import urlsplit
s=json.loads(os.environ['STATUS_JSON']);e={}
for row in (pathlib.Path(os.environ['ROOT'])/'backend/.env').read_text().splitlines():
 k,sep,v=row.partition('=')
 if sep and k.strip()=='STERLING_CLOUDFLARE_HOSTNAME':e[k.strip()]=v.strip().strip('"\'')
assert s.get('mode')=='named' and s.get('manager_running') is True and s.get('gateway_running') is True
assert s.get('manager_pid')==int(os.environ['WEB_PID'])
assert urlsplit(s.get('cloudflare_url','')).hostname=='www.sterlinghq.me'
assert urlsplit(e.get('STERLING_CLOUDFLARE_HOSTNAME','')).hostname=='www.sterlinghq.me'
PY
probe "$OLD"

printf '\n=== STAGE ISOLATED IMMUTABLE FRONTEND ===\n'
STAGER="$(mktemp "$ROOT/scripts/.control-stage-XXXXXXXX.py")"
trap 'rm -f -- "$STAGER"' EXIT
git show "$NEW:scripts/stage_immutable_ui.py" > "$STAGER"
[[ "$(git hash-object "$STAGER")" == "$(git rev-parse "$NEW:scripts/stage_immutable_ui.py")" ]] || fail 'Unreviewed frontend stager'
python3 "$STAGER" "$NEW" "$REF"
rm -f -- "$STAGER"
trap - EXIT
[[ -d "$NEW_DIR" && ! -L "$NEW_DIR" ]] || fail 'Immutable build not staged'
TARGET_DIR="$NEW_DIR" TARGET_SHA="$NEW" python3 - <<'PY' || fail 'Staged release is unverified'
import json,os,pathlib
p=pathlib.Path(os.environ['TARGET_DIR']);sha=os.environ['TARGET_SHA']
assert json.loads((p/'sterling-build.json').read_text())['sha']==sha
assert json.loads((p/'sterling-changelog.json').read_text())['buildSha']==sha
s=(p/'login.html').read_text()
assert 'palette mirrors SDL_CONTROL_COLOR' in s and '--action:#c4b5fd' in s and '--action:#6d28d9' in s and 'class="verification-entry"' in s and 'id="open-existing"' in s
assert 'id="password-form"' in s and 'id="mfa-form"' in s
assert '/assets/' not in s
PY
[[ "$(readlink -f .runtime/stack/published)" == "$OLD_DIR" ]] || fail 'Published pointer changed during staging'
[[ "$(systemctl --user show sterling-web.service -p MainPID --value)" == "$WEB_PID" ]] || fail 'Web PID changed during staging'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" && "$(be_sha)" == "$BASE" ]] || fail 'Backend changed during staging'

printf '\n=== PREPARE WEB-ONLY ROLLBACK ===\n'
ROLLBACK="$(mktemp -d "$ROOT/.runtime/stack/.control-login-rollback-XXXXXXXX")"
cp -p backend/.env "$ROLLBACK/env"
DROP_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
DROP="$DROP_DIR/zzzzzzzzzz-reviewed-login-only.conf"
[[ -d "$DROP_DIR" && ! -L "$DROP_DIR" && -f "$DROP" && ! -L "$DROP" ]] || fail 'Reviewed systemd web drop-in missing'
grep -qx '# Sterling reviewed login-only web release' "$DROP" || fail 'Systemd drop-in owner changed'
cp -p "$DROP" "$ROLLBACK/dropin"
NEW_MANAGER="$ROOT/scripts/.sterling-web-$NEW.py"
if [[ ! -e "$NEW_MANAGER" && ! -L "$NEW_MANAGER" ]]; then
 temp="$(mktemp "$ROOT/scripts/.control-manager-XXXXXXXX.py")"
 git show "$NEW:scripts/sterling_stack.py" > "$temp";chmod 600 "$temp";mv -n "$temp" "$NEW_MANAGER"
fi
[[ -f "$NEW_MANAGER" && ! -L "$NEW_MANAGER" && "$(git hash-object "$NEW_MANAGER")" == "$(git rev-parse "$NEW:scripts/sterling_stack.py")" ]] || fail 'Reviewed new manager identity invalid'
python3 -m py_compile "$NEW_MANAGER" || fail 'Manager syntax invalid'
CHANGED=0; LOCAL=0; SUCCESS=0
finish(){
 rc=$?;trap - EXIT
 if (( rc != 0 && CHANGED == 1 && LOCAL == 0 ));then
  echo 'Rolling back web-only publisher settings after unverified local activation.' >&2
  cp -p "$ROLLBACK/env" backend/.env || true
  cp -p "$ROLLBACK/dropin" "$DROP" || true
  if [[ "$(readlink -f .runtime/stack/published 2>/dev/null || true)" == "$NEW_DIR" ]];then
   link="$ROOT/.runtime/stack/.restore-old-$$";ln -s "$OLD_DIR" "$link" && mv -Tf "$link" "$ROOT/.runtime/stack/published" || true
  fi
  systemctl --user daemon-reload || true
  systemctl --user restart sterling-web.service || true
 elif (( rc != 0 && LOCAL == 1 ));then
  echo 'Local new release proven. Public-edge proof failed; leaving protected gateway active.' >&2
 fi
 echo "ROLLBACK_EVIDENCE=$ROLLBACK"
 exit "$rc"
}
trap finish EXIT
CHANGED=1
REF_NAME="$REF" python3 - <<'PY'
import os,pathlib,tempfile
p=pathlib.Path('backend/.env');rows=p.read_text().splitlines(keepends=True)
changes={'STERLING_PUBLISH_REF':os.environ['REF_NAME'],'STERLING_PUBLISH_FETCH':'0'}
seen=set();new=[]
for row in rows:
 k,sep,v=row.partition('=');k=k.strip()
 if sep and k in changes:
  if k not in seen:new.append(f'{k}={changes[k]}\n');seen.add(k)
 else:new.append(row)
for k,v in changes.items():
 if k not in seen:new.append(f'{k}={v}\n')
fd,t=tempfile.mkstemp(dir=p.parent,prefix='.control-publish-env-',text=True)
try:
 os.fchmod(fd,p.stat().st_mode & 0o777)
 with os.fdopen(fd,'w') as f:f.writelines(new);f.flush();os.fsync(f.fileno())
 os.replace(t,p)
finally:
 if os.path.exists(t):os.unlink(t)
PY
TMP="$(mktemp "$DROP_DIR/.control-publish-XXXXXXXX.conf")"
{
 echo '# Sterling reviewed login-only web release';echo '[Service]';echo 'ExecStart='
 printf 'ExecStart=%s/backend/.venv/bin/python %s %s\n' "$ROOT" "$NEW_MANAGER" "$ARGS"
} > "$TMP"
chmod 600 "$TMP";mv -f "$TMP" "$DROP"
systemctl --user daemon-reload
python3 -c "$VALIDATOR" "$ROOT" --target "$NEW" --expected-args "$ARGS" --loaded-only >/dev/null || fail 'New reviewed manager not loaded'

printf '\n=== RESTART WEB SERVICE ONLY ===\n'
systemctl --user restart sterling-web.service
WEB_OK=0
for attempt in $(seq 1 25);do
 if python3 -c "$VALIDATOR" "$ROOT" --target "$NEW" --expected-args "$ARGS" >/dev/null 2>&1;then WEB_OK=1;break;fi
 sleep 1
done
[[ "$WEB_OK" == 1 ]] || fail 'Reviewed web process did not start'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" && "$(be_sha)" == "$BASE" ]] || fail 'Backend identity changed'

printf '\n=== VERIFY LOCAL AND PUBLIC RELEASE ===\n'
for attempt in $(seq 1 32);do
 if probe "$NEW" >/dev/null 2>&1;then
  if curl -fsS --max-time 8 -o "$ROLLBACK/public-login-check.html" https://www.sterlinghq.me/login && grep -q -- '--action:#c4b5fd' "$ROLLBACK/public-login-check.html" && grep -q -- '--action:#6d28d9' "$ROLLBACK/public-login-check.html";then LOCAL=1;SUCCESS=1;break;fi
 fi
 if EXPECTED="$NEW" python3 - <<'PY' >/dev/null 2>&1
import json,os,urllib.request
from scripts.release_probe import probe_headers
base='http://127.0.0.1:5180';url=base+'/__sterling_web_health'
with urllib.request.urlopen(urllib.request.Request(url,headers={**probe_headers(url),'User-Agent':'Sterling-Release-Verification/1'}),timeout=3) as r:d=json.load(r)
assert d.get('ready') is True and d.get('release_commit')==os.environ['EXPECTED']
with urllib.request.urlopen(base+'/login',timeout=3) as r:
 text=r.read().decode();assert '--action:#c4b5fd' in text and '--action:#6d28d9' in text
PY
 then LOCAL=1;fi
 sleep 2
done
[[ "$SUCCESS" == 1 ]] || fail 'New signed public release not verified'
probe "$NEW"
for spec in '/administration:302' '/sterling-build.json:404' '/media/interface.css:404';do
 path="${spec%:*}";expected="${spec##*:}"
 actual="$(curl -sS --max-time 12 -o /dev/null -w '%{http_code}' "https://www.sterlinghq.me$path")"
 echo "$path HTTP $actual"
 [[ "$actual" == "$expected" ]] || fail "Anonymous access policy changed for $path"
done
[[ "$(readlink -f .runtime/stack/published)" == "$NEW_DIR" ]] || fail 'Published pointer changed'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" ]] || fail 'Backend PID changed'
[[ "$(systemctl --user show sterling-backend.service -p ExecMainStartTimestamp --value)" == "$BE_START" ]] || fail 'Backend restarted'
[[ "$(be_sha)" == "$BASE" ]] || fail 'Backend revision changed'
[[ "$(git hash-object scripts/serve_frontend.mjs)" == "$EXPECTED_GATEWAY" && "$(git hash-object scripts/media_document_assets.mjs)" == "$EXPECTED_MEDIA" ]] || fail 'Echo Space gateway changed'
SAFETY="$(./scripts/sterling-safe-mode status)"
grep -Eq '^SAFE MODE[[:space:]]+ON' <<< "$SAFETY" || fail 'SAFE_MODE changed'
grep -Eq '^KILL SWITCH[[:space:]]+ENGAGED' <<< "$SAFETY" || fail 'HALT changed'
grep -Eq '^New trades[[:space:]]+BLOCKED' <<< "$SAFETY" || fail 'New entries not blocked'
SUCCESS=1
printf '\nWEB_STERLING_CONTROL_PALETTE_PUBLISHED_AND_VERIFIED\nRELEASE=%s\nBACKEND_UNCHANGED=%s\nECHO_SPACE_GATEWAY_PRESERVED\nSAFE_MODE_AND_HALT_PRESERVED\n' "$NEW" "$BASE"
