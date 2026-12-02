#!/usr/bin/env bash
# Publish TV/Radio UI from a fixed backend-compatible Git release ref.
# A newer main may contain auth/runtime Python changes that must NOT be
# treated as frontend-only or deployed through the web manager.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
umask 077
source "$ROOT/scripts/web_release_lock.sh"
sterling_web_release_lock
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0

APPROVED_SHA=56e9300fa23a6b33861dcb99431a8c5e3cf7f077
# Independently reviewed web-manager code; do not silently adopt future main
# supervisor logic when later commits introduce different trading contracts.
MANAGER_SHA=e45a2607156d71fa75c9fc4ddeec581f30f9ad9e
RELEASE_BRANCH=release/presentation-tv-radio-compatible-20261112
RELEASE_REF="refs/remotes/origin/$RELEASE_BRANCH"
EXPECTED_WEB_HOST=www.sterlinghq.me
abort() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }

# Do not alter checkout, broker control, databases, backups, or the public
# frontend pointer. A release source branch must resolve to its immutable SHA.
[[ -d .git || -f .git ]] || abort 'no Git checkout'
[[ -f backend/.env && ! -L backend/.env ]] || abort 'existing backend/.env is unavailable or a symlink'
[[ -d scripts && ! -L scripts ]] || abort 'scripts directory is not a regular directory'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || abort 'trading backend service inactive'
[[ "$(timeout 20s systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || abort 'web service inactive'
BEFORE_BACKEND_PID="$(timeout 20s systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BEFORE_BACKEND_PID" =~ ^[1-9][0-9]*$ ]] || abort 'cannot verify broker backend supervisor identity'

# Freeze both reviewed manager source and approved UI branch independently.
timeout 90s git fetch --no-tags origin \
  "refs/heads/$RELEASE_BRANCH:$RELEASE_REF" \
  refs/heads/main:refs/remotes/origin/main
[[ "$(git rev-parse --verify "$RELEASE_REF^{commit}")" == "$APPROVED_SHA" ]] || abort 'approved presentation branch unexpectedly changed'
BUILD_HELPER_SHA="$(git rev-parse --verify refs/remotes/origin/main^{commit})"
git cat-file -e "$MANAGER_SHA:scripts/sterling_stack.py" || abort 'reviewed web manager source unavailable'
git merge-base --is-ancestor "$APPROVED_SHA" "$MANAGER_SHA" || abort 'manager source history does not include approved UI'
git merge-base --is-ancestor "$MANAGER_SHA" "$BUILD_HELPER_SHA" || abort 'current release helper is not descended from reviewed manager'

BACKEND_SHA="$(python3 - <<'PY'
import json, urllib.request
try:
    with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=6) as response:
        print(json.load(response).get('backend_sha',''))
except (OSError,ValueError,TypeError):
    raise SystemExit(2)
PY
)" || abort 'cannot query running backend identity'
[[ "$BACKEND_SHA" == "$APPROVED_SHA" ]] || abort "backend SHA $BACKEND_SHA is not the approved $APPROVED_SHA; do not risk MFA/backend skew"
# Defend direct invocations of the older pinned-media helper against replacing
# a newer, already compatible, publicly verified presentation release.
if git cat-file -e "$BUILD_HELPER_SHA:scripts/check_presentation_noop.py" 2>/dev/null; then
  if python3 -c "$(git show "$BUILD_HELPER_SHA:scripts/check_presentation_noop.py")" "$BACKEND_SHA" "$BUILD_HELPER_SHA"; then
    exit 0
  fi
fi
# Media HTML is read afresh by the running backend; the web gateway script is
# executed afresh after web-only restart. Verify the installed bytes against
# the approved commit (not against mutable local HEAD or remote main).
for path in backend/app/media_templates/tv.html backend/app/media_templates/radio.html scripts/serve_frontend.mjs; do
  [[ -f "$path" && ! -L "$path" ]] || abort "required media/gateway file is missing or symlinked: $path"
  expected_blob="$(git rev-parse --verify "$APPROVED_SHA:$path")" || abort "approved Git source missing: $path"
  [[ "$(git hash-object -- "$path")" == "$expected_blob" ]] || abort "installed $path differs from approved media release; preserve local changes and review"
done
[[ "$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')" =~ ^[0-9]+$ ]] || abort 'disk headroom unreadable'
free_kib="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
(( free_kib >= 2097152 )) || abort 'less than 2 GiB of disk headroom'

BEFORE_STATUS="$(./sterling.sh status)" || abort 'cannot inspect active web gateway'
CURRENT_UI_SHA="$(BEFORE_STATUS="$BEFORE_STATUS" python3 - <<'PYUI'
import json,os,re
sha=json.loads(os.environ['BEFORE_STATUS']).get('release_commit','')
if not isinstance(sha,str) or not re.fullmatch(r'[a-f0-9]{40}',sha):
    raise SystemExit(2)
print(sha)
PYUI
)" || abort 'cannot verify currently published UI commit'
git merge-base --is-ancestor "$CURRENT_UI_SHA" "$APPROVED_SHA" || abort 'approved media UI would downgrade or diverge from the current public release'
BEFORE_STATUS="$BEFORE_STATUS" EXPECTED_WEB_HOST="$EXPECTED_WEB_HOST" ROOT="$ROOT" python3 - <<'PY' || abort 'current web service or hostname provenance is unverified'
import json,os,pathlib,sys
from urllib.parse import urlsplit
s=json.loads(os.environ['BEFORE_STATUS'])
name=urlsplit(s.get('cloudflare_url','')).hostname
if (s.get('manager_running') is not True or s.get('gateway_running') is not True
        or s.get('mode')!='named' or name!=os.environ['EXPECTED_WEB_HOST']
        or s.get('manager_script_kind') not in {'pinned','canonical'}):
    sys.exit(2)
path=pathlib.Path(os.environ['ROOT'])/'backend/.env'
values={}
for line in path.read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep: values[key.strip()]=value.strip().strip('"\'')
if urlsplit(values.get('STERLING_CLOUDFLARE_HOSTNAME','')).hostname!=name:
    sys.exit(2)
PY

# Service ownership must match this checkout before a web-only override.
SERVICE_ENTRY="$(timeout 20s systemctl --user show sterling-web.service -p ExecStart --value)"
[[ "$SERVICE_ENTRY" == *"$ROOT/scripts/"* && "$SERVICE_ENTRY" == *' run --skip-build'* ]] || abort 'web service entrypoint does not belong to Sterling checkout'

# Stage the approved immutable UI in a distinct temporary source tree.
# Never share the pinned supervisor's mutable npm build directory.
STAGE_SCRIPT="$(mktemp "$ROOT/scripts/.approved-media-stage-XXXXXXXX.py")"
trap 'rm -f -- "$STAGE_SCRIPT"' EXIT
git show "$BUILD_HELPER_SHA:scripts/stage_immutable_ui.py" > "$STAGE_SCRIPT"
[[ -s "$STAGE_SCRIPT" ]] || abort 'reviewed independent staging helper missing'
[[ "$(git hash-object "$STAGE_SCRIPT")" == "$(git rev-parse "$BUILD_HELPER_SHA:scripts/stage_immutable_ui.py")" ]] || abort 'stager source changed during checkout'
python3 "$STAGE_SCRIPT" "$APPROVED_SHA" "$RELEASE_REF" || abort 'immutable UI stage failed; see .runtime/stack/isolated-stage-build.log'

# Verify both build identity records. The approved UI SHA, not current main,
# is the target because new main includes unreleased authentication Python.
APPROVED_SHA="$APPROVED_SHA" python3 - <<'PY' || abort 'staged release failed immutable identity verification'
import json,os,pathlib,sys
sha=os.environ['APPROVED_SHA']
p=pathlib.Path('.runtime/stack/releases')/sha
if not p.is_dir() or p.is_symlink() or not (p/'index.html').is_file():sys.exit(2)
for f,k in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
    if (p/f).is_symlink() or json.loads((p/f).read_text()).get(k)!=sha:sys.exit(2)
PY

# Install an exact Git-blob reviewed web manager as the new supervisor entry.
PIN="$ROOT/scripts/.sterling-web-$MANAGER_SHA.py"
MANAGER_BLOB="$(git rev-parse "$MANAGER_SHA:scripts/sterling_stack.py")"
if [[ ! -e "$PIN" && ! -L "$PIN" ]]; then
  TMP_MANAGER="$(mktemp "$ROOT/scripts/.web-manager-stage-XXXXXXXX.py")"
  git show "$MANAGER_SHA:scripts/sterling_stack.py" > "$TMP_MANAGER"
  [[ "$(git hash-object "$TMP_MANAGER")" == "$MANAGER_BLOB" ]] || abort 'manager Git blob mismatch'
  python3 - "$TMP_MANAGER" <<'PY'
import ast,pathlib,sys
ast.parse(pathlib.Path(sys.argv[1]).read_text())
PY
  chmod 600 "$TMP_MANAGER"
  mv -n "$TMP_MANAGER" "$PIN"
fi
[[ -f "$PIN" && ! -L "$PIN" && "$(git hash-object "$PIN")" == "$MANAGER_BLOB" ]] || abort 'reviewed manager identity not verified'

# Preserve original enrollment and any existing managed drop-in so a failed
# web-only activation can be rolled back. Never echo .env or its credentials.
ROLLBACK_DIR="$(mktemp -d "$ROOT/.runtime/stack/.media-deploy-rollback-XXXXXXXX")"
chmod 700 "$ROLLBACK_DIR"
cp -p backend/.env "$ROLLBACK_DIR/env"
WEB_DROPIN_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
WEB_DROPIN="$WEB_DROPIN_DIR/zzzzzzzz-compatible-media-ui.conf"
mkdir -p "$WEB_DROPIN_DIR"
[[ ! -L "$WEB_DROPIN_DIR" && ! -L "$WEB_DROPIN" ]] || abort 'web service drop-in directory is untrusted'
HAD_DROPIN=0
if [[ -e "$WEB_DROPIN" ]]; then
  [[ -f "$WEB_DROPIN" ]] || abort 'existing web service drop-in not a regular file'
  grep -qx '# Sterling approved media presentation release' "$WEB_DROPIN" || abort 'existing web service drop-in is operator-owned'
  cp -p "$WEB_DROPIN" "$ROLLBACK_DIR/dropin"
  HAD_DROPIN=1
fi
CONFIG_WRITTEN=0
WEB_RESTART_ATTEMPTED=0
DEPLOY_SUCCESS=0
cleanup() {
  result=$?
  trap - EXIT
  if (( result != 0 && CONFIG_WRITTEN == 1 )); then
    echo 'Web activation failed: recovering previous publisher configuration.' >&2
    cp -p -- "$ROLLBACK_DIR/env" "$ROOT/backend/.env" || true
    if (( HAD_DROPIN == 1 )); then
      cp -p -- "$ROLLBACK_DIR/dropin" "$WEB_DROPIN" || true
    else
      rm -f -- "$WEB_DROPIN" || true
    fi
    systemctl --user daemon-reload || true
    if (( WEB_RESTART_ATTEMPTED == 1 )); then
      systemctl --user restart sterling-web.service || true
    fi
  fi
  if (( result == 0 && DEPLOY_SUCCESS == 1 )); then
    rm -rf -- "$ROLLBACK_DIR"
  else
    echo "Preserved recovery evidence at $ROLLBACK_DIR" >&2
  fi
  rm -f -- "$STAGE_SCRIPT"
  exit "$result"
}
trap cleanup EXIT

# Environment rewrite updates ONLY the presentation ref and fetch toggle.
APPROVED_REF="$RELEASE_REF" python3 - <<'PY'
import os, pathlib, tempfile
file=pathlib.Path('backend/.env');source=file.read_text().splitlines(keepends=True)
updates={'STERLING_PUBLISH_REF':os.environ['APPROVED_REF'],'STERLING_PUBLISH_FETCH':'0'}
seen=set();out=[]
for line in source:
    key,sep,_=line.partition('='); key=key.strip()
    if sep and key in updates:
        if key not in seen:out.append(f'{key}={updates[key]}\n');seen.add(key)
    else:out.append(line)
if out and not out[-1].endswith('\n'):out.append('\n')
for key,value in updates.items():
    if key not in seen:out.append(f'{key}={value}\n')
fd,temp=tempfile.mkstemp(dir=file.parent,prefix='.env.present.',text=True)
try:
    os.fchmod(fd,0o600)
    with os.fdopen(fd,'w') as stream:
        stream.writelines(out);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,file)
finally:
    if os.path.exists(temp):os.unlink(temp)
PY
CONFIG_WRITTEN=1
TMP_DROPIN="$(mktemp "$WEB_DROPIN_DIR/.compatible-media-stage-XXXXXXXX.conf")"
{
  echo '# Sterling approved media presentation release'
  echo '[Service]'
  echo 'ExecStart='
  printf 'ExecStart=%s/backend/.venv/bin/python %s run --skip-build\n' "$ROOT" "$PIN"
} > "$TMP_DROPIN"
chmod 600 "$TMP_DROPIN"
mv -f -- "$TMP_DROPIN" "$WEB_DROPIN"
systemctl --user daemon-reload
ACTIVE_EXEC="$(timeout 20s systemctl --user show sterling-web.service -p ExecStart --value)"
[[ "$ACTIVE_EXEC" == *"$PIN run --skip-build"* ]] || abort 'systemd did not accept reviewed web-only entrypoint'

# The only service interruption is for the public web manager; do NOT restart
# the backend, whose current MFA version is the compatibility authority.
echo "Activating approved media UI $APPROVED_SHA on existing Cloudflare domain."
WEB_RESTART_ATTEMPTED=1
systemctl --user restart sterling-web.service || abort 'web service restart failed'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p MainPID --value)" == "$BEFORE_BACKEND_PID" ]] || abort 'broker backend supervisor changed during web-only release'

# Verify the actual service and both local/public release identities.
for ((i=1;i<=40;i++)); do
  if APPROVED_SHA="$APPROVED_SHA" RELEASE_REF="$RELEASE_REF" python3 - <<'PY'
import json,os,subprocess,sys,urllib.request
from scripts.release_probe import probe_headers
sha=os.environ['APPROVED_SHA'];ref=os.environ['RELEASE_REF']
try:
    status=json.loads(subprocess.check_output(['./sterling.sh','status'],timeout=5))
    if (status.get('release_ref')!=ref or status.get('release_auto_fetch') is not False
        or status.get('backend_runtime_sha')!=sha or not status.get('manager_running')):sys.exit(1)
    for url in ('http://127.0.0.1:5180/__sterling_web_health',
                'https://www.sterlinghq.me/__sterling_web_health'):
        request=urllib.request.Request(url,headers={'User-Agent':'Sterling-Approved-UI/1','Accept':'application/json', **probe_headers(url)})
        with urllib.request.urlopen(request,timeout=5) as response:
            if json.load(response).get('release_commit')!=sha:sys.exit(1)
except (OSError,ValueError,subprocess.SubprocessError):sys.exit(1)
PY
  then
    DEPLOY_SUCCESS=1
    printf 'VERIFIED: web UI %s, broker backend unchanged, local and Cloudflare consistent.\n' "$APPROVED_SHA"
    break
  fi
  sleep 2
done
(( DEPLOY_SUCCESS == 1 )) || abort 'release activation not verified on both local and Cloudflare; restoring prior web configuration'
