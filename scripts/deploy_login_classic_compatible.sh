#!/usr/bin/env bash
# Sterling: SHA-pinned, FRONTEND-ONLY compatible login release.
# Changes only the presentation publisher environment and web service.
# Never restarts the trading backend, modifies broker state, or disables gates.
set -Eeuo pipefail
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
BACKEND=da35478086d324173b2033c01e79681c234f8845
MERGED=6f8f157edb1bf697f43766c8d3658ed0c5f94db9
TARGET=9bf8094194224e9828ccd3c13a3407c83dc60ac0
RELEASE=release/login-classic-compatible-backend-da354780-20261119
REF="refs/remotes/origin/$RELEASE"
WEB=https://www.sterlinghq.me
abort(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }

cd "$(git rev-parse --show-toplevel)"
ROOT="$PWD"
[[ -f backend/.env && ! -L backend/.env ]] || abort 'existing backend/.env missing or symlinked'
[[ -d scripts && ! -L scripts ]] || abort 'untrusted scripts directory'
[[ -d .runtime/stack && ! -L .runtime/stack ]] || abort 'untrusted runtime directory'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || abort 'backend service not active'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || abort 'web service not active'
BACKEND_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
WEB_PID="$(systemctl --user show sterling-web.service -p MainPID --value)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ && "$WEB_PID" =~ ^[1-9][0-9]*$ ]] || abort 'service PID unavailable'
RUNNING_STATUS="$(./sterling.sh status)" || abort 'cannot query web manager'

if ! RUNNING_STATUS="$RUNNING_STATUS" BACKEND="$BACKEND" WEB_PID="$WEB_PID" WEB="$WEB" TARGET="$TARGET" python3 - <<'PY'
import json,os,sys
s=json.loads(os.environ['RUNNING_STATUS'])
expected={
 'backend_runtime_sha':os.environ['BACKEND'],
 'manager_pid':int(os.environ['WEB_PID']),
 'mode':'named',
 'cloudflare_url':os.environ['WEB'],
}
if any(s.get(k)!=v for k,v in expected.items()):
    print('BLOCKED: backend identity, web ownership, or named hostname differs');sys.exit(2)
for k in ('manager_running','gateway_running','backend_ready','backend_process_verified'):
    if s.get(k) is not True:
        print('BLOCKED: unhealthy service state: '+k);sys.exit(2)
if s.get('manager_script_kind') not in ('pinned','canonical'):
    print('BLOCKED: unverified presentation manager source');sys.exit(2)
if s.get('release_commit') not in (os.environ['BACKEND'],os.environ['TARGET']):
    print('BLOCKED: another UI release is active; no downgrade');sys.exit(2)
if s.get('release_ref') not in ('origin/main','refs/remotes/origin/'+
  'release/login-classic-compatible-backend-da354780-20261119'):
    print('BLOCKED: another publisher ref is operator-owned');sys.exit(2)
PY
then abort 'presentation preflight failed'; fi

LIVE_BACKEND="$(python3 - <<'PY'
import json,urllib.request
try:
    with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=6) as r:
        print(json.load(r).get('backend_sha',''))
except (ValueError,OSError,TypeError):
    raise SystemExit(2)
PY
)" || abort 'cannot independently establish running backend SHA'
[[ "$LIVE_BACKEND" == "$BACKEND" ]] || abort 'running backend does not match compatible release baseline'
FREE="$(df -Pk . | awk 'NR==2{print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 2097152 )) || abort 'less than 2 GiB available; keep existing release'

# Immutable sources: GitHub main contains PR #738 but has newer broker code.
# The compatible release must be based on the ACTUALLY RUNNING backend.
git fetch --no-tags origin \
  "refs/heads/$RELEASE:$REF" \
  refs/heads/main:refs/remotes/origin/main
[[ "$(git rev-parse --verify "$REF^{commit}")" == "$TARGET" ]] || abort 'compatible release ref moved'
git merge-base --is-ancestor "$BACKEND" "$TARGET" || abort 'backend baseline not an ancestor'
git merge-base --is-ancestor "$MERGED" origin/main || abort 'reviewed merged PR no longer in main'
[[ "$(git rev-parse "$BACKEND:backend")" == "$(git rev-parse "$TARGET:backend")" ]] ||
  abort 'backend tree differs from running release'
git diff --quiet "$BACKEND" "$TARGET" -- scripts/serve_frontend.mjs \
  frontend/src/utils/api.ts frontend/vite.config.ts frontend/buildBackendFingerprint.ts \
  frontend/src/appearance/preferences.ts || abort 'gateway or critical frontend contracts changed'

COUNT="$(git diff --name-only "$BACKEND" "$TARGET" | wc -l)"
[[ "$COUNT" -eq 10 ]] || abort 'unexpected compatible-release file count'
while IFS= read -r path; do
  [[ "$path" == frontend/* ]] || abort "unexpected non-frontend path $path"
  [[ "$(git rev-parse "$TARGET:$path")" == "$(git rev-parse "$MERGED:$path")" ]] ||
    abort "release does not match merged PR: $path"
done < <(git diff --name-only "$BACKEND" "$TARGET")

# Stage exactly the Git-committed frontend. No checkout or broker changes.
STAGER="$(mktemp "$ROOT/scripts/.login-stage-XXXXXXXX.py")"
trap 'rm -f -- "$STAGER"' EXIT
git show "$MERGED:scripts/stage_immutable_ui.py" > "$STAGER"
[[ "$(git hash-object "$STAGER")" == "$(git rev-parse "$MERGED:scripts/stage_immutable_ui.py")" ]] ||
  abort 'isolated staging helper identity mismatch'
python3 "$STAGER" "$TARGET" "$REF"
rm -f -- "$STAGER"
trap - EXIT

# Stager validates index.html and both embedded commit-identity records.
# Recheck independently before replacing the presentation service.
TARGET="$TARGET" python3 - <<'PY' || abort 'built artifact identity could not be verified'
import json,os,pathlib,sys
root=pathlib.Path('.runtime/stack/releases')
sha=os.environ['TARGET'];r=root/sha
if r.is_symlink() or not r.is_dir() or (r/'index.html').is_symlink() or not (r/'index.html').is_file():
    sys.exit(2)
for name,key in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
    p=r/name
    if p.is_symlink() or json.loads(p.read_text()).get(key)!=sha:sys.exit(2)
PY

ENV_BACKUP_DIR="$(mktemp -d "$ROOT/.runtime/stack/.login-release-XXXXXXXX")"
chmod 700 "$ENV_BACKUP_DIR"
cp -p backend/.env "$ENV_BACKUP_DIR/backend.env"
[[ -f .runtime/stack/published.json ]] && cp -p .runtime/stack/published.json "$ENV_BACKUP_DIR/published.json" || true
PREVIOUS_SHA="$(basename "$(readlink -f .runtime/stack/published)")"
[[ "$PREVIOUS_SHA" == "$BACKEND" || "$PREVIOUS_SHA" == "$TARGET" ]] ||
  abort 'active immutable UI changed during staging'
CONFIG_UPDATED=0
VERIFIED=0
rollback(){
  result=$?
  trap - EXIT
  if (( result != 0 && CONFIG_UPDATED == 1 && VERIFIED == 0 )); then
    echo 'Deployment unverified: restoring previous publisher and immutable UI pointer' >&2
    cp -p -- "$ENV_BACKUP_DIR/backend.env" "$ROOT/backend/.env" || true
    PREVIOUS_SHA="$PREVIOUS_SHA" TARGET="$TARGET" ROOT="$ROOT" ENV_BACKUP_DIR="$ENV_BACKUP_DIR" python3 - <<'PY' || true
import os,pathlib,sys
root=pathlib.Path(os.environ['ROOT']);state=root/'.runtime/stack'
releases=state/'releases';pointer=state/'published'
old=releases/os.environ['PREVIOUS_SHA'];new=releases/os.environ['TARGET']
try:
    if (pointer.is_symlink() and pointer.resolve()==new.resolve() and
        old.is_dir() and not old.is_symlink() and (old/'index.html').is_file()):
        temp=state/'published.login-rollback.tmp'
        if temp.exists() or temp.is_symlink():raise RuntimeError('rollback temp already exists')
        temp.symlink_to(old,target_is_directory=True)
        temp.replace(pointer)
        backup=pathlib.Path(os.environ['ENV_BACKUP_DIR'])/'published.json'
        if backup.is_file():
            pending=state/'published.login-rollback.json.tmp'
            if pending.exists():raise RuntimeError('manifest rollback temp already exists')
            pending.write_bytes(backup.read_bytes());pending.replace(state/'published.json')
except Exception as e:
    print('WARN: automatic UI pointer rollback incomplete; inspect operator status',file=sys.stderr)
PY
    systemctl --user restart sterling-web.service || true
  fi
  if (( result == 0 && VERIFIED == 1 )); then
    rm -rf -- "$ENV_BACKUP_DIR"
  else
    echo "Local rollback evidence retained in $ENV_BACKUP_DIR" >&2
  fi
  exit "$result"
}
trap rollback EXIT

# Atomic rewrite of presentation-only config. Do not touch broker settings.
REF="$REF" python3 - <<'PY' || abort 'unable to enroll compatible presentation ref'
import os,pathlib,tempfile
target=pathlib.Path('backend/.env')
lines=target.read_text().splitlines(keepends=True)
values={'STERLING_PUBLISH_REF':os.environ['REF'],'STERLING_PUBLISH_FETCH':'0'}
out=[];seen=set()
for line in lines:
    key,sep,_=line.partition('=');key=key.strip()
    if sep and key in values:
        if key not in seen:out.append(f'{key}={values[key]}\n');seen.add(key)
    else:out.append(line)
if out and not out[-1].endswith('\n'):out.append('\n')
for k,v in values.items():
    if k not in seen:out.append(f'{k}={v}\n')
fd,tmp=tempfile.mkstemp(prefix='.env.login-',dir=target.parent)
try:
    os.fchmod(fd,0o600)
    with os.fdopen(fd,'w') as stream:
        stream.writelines(out);stream.flush();os.fsync(stream.fileno())
    os.replace(tmp,target)
finally:
    if os.path.exists(tmp):os.unlink(tmp)
PY
CONFIG_UPDATED=1

echo 'Activating compatible immutable login UI (web-only service restart)'
systemctl --user restart sterling-web.service ||
  abort 'web-only restart failed; preserving broker backend'

for check in {1..35}; do
  [[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] ||
    abort 'backend service identity changed during web-only publication'
  if TARGET="$TARGET" BACKEND="$BACKEND" REF="$REF" WEB="$WEB" python3 - <<'PY'
import json,os,subprocess,sys,urllib.request
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=12))
    expected={'backend_runtime_sha':os.environ['BACKEND'],
      'release_ref':os.environ['REF'],'release_auto_fetch':False,
      'release_commit':os.environ['TARGET'],
      'local_release_commit':os.environ['TARGET'],
      'cloudflare_release_commit':os.environ['TARGET'],
      'release_stale':False,'gateway_running':True,
      'backend_ready':True,'backend_process_verified':True}
    if any(s.get(k)!=v for k,v in expected.items()):sys.exit(1)
    if s.get('release_error') or s.get('release_failure_reason'):sys.exit(1)
    for origin in ('http://127.0.0.1:5180',os.environ['WEB']):
        from scripts.release_probe import probe_headers
        url=origin+'/__sterling_web_health'
        req=urllib.request.Request(url,headers={'Accept':'application/json',**probe_headers(url)})
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req,timeout=8) as response:
            result=json.load(response)
        if (result.get('release_commit')!=os.environ['TARGET']
              or result.get('ready') is not True):sys.exit(1)
except (OSError,ValueError,TypeError,subprocess.SubprocessError):
    sys.exit(1)
PY
  then
    VERIFIED=1
    echo "DEPLOYED AND VERIFIED: $TARGET"
    echo "Public site: $WEB"
    echo "Broker backend unchanged: $BACKEND"
    ./sterling.sh status
    exit 0
  fi
  sleep 2
done
abort 'local/public SHA validation failed; reverting web-only publication'
