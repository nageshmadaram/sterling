#!/usr/bin/env bash
# SterlingHQ: frozen desktop/mobile sign-in with transparent public-health diagnostics.
# Reads immutable Git blobs; never checks out/reset/stashes tracked local edits.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "$HOME/Sterling" || exit 2

fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
BASE='5ad8e64a27d2caba771cbd246e9e0cc98ba3ce4d'
TARGET='1586267d6b36ca72e54bb2e7f3b4659ca6615d6a'
BACKEND='da35478086d324173b2033c01e79681c234f8845'
MANAGER='c00027baa19929de94d850ec425a580235986c94'
NEW_BRANCH='release/signature-workspace-login-frozen-1586267d-20261123'
NEW_REF="refs/remotes/origin/$NEW_BRANCH"
OLD_REF='refs/remotes/origin/release/signin-editorial-polish-da354780-20261122'
STAGER_COMMIT='cf39a57bce84e54629d675f6e2139bf69371599a'
STAGER_BLOB='e66db0d72dbc14b4c3860d3aab346cf23175f192'
export BASE TARGET BACKEND MANAGER NEW_REF OLD_REF

echo '=== SterlingHQ frozen desktop/mobile sign-in: backend-preserving release ==='
[[ -d .git || -f .git ]] || fail 'Git checkout unavailable'
[[ -d scripts && ! -L scripts ]] || fail 'Untrusted scripts directory'
[[ -f backend/.env && ! -L backend/.env ]] || fail 'Invalid backend environment file'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || fail 'Trading backend inactive'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || fail 'Presentation supervisor inactive'
BROKER_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BROKER_PID" =~ ^[1-9][0-9]*$ ]] || fail 'No verified backend supervisor PID'
available="$(df -Pk . | awk 'NR==2{print $4}')"
[[ "$available" =~ ^[0-9]+$ ]] && (( available >= 2097152 )) || fail 'Less than 2 GiB free; existing release unchanged'
available_inodes="$(df -Pi . | awk 'NR==2{print $4}')"
[[ "$available_inodes" =~ ^[0-9]+$ ]] && (( available_inodes >= 2000 )) || fail 'Insufficient free inodes'

echo '=== Check immutable release branch ==='
git fetch --no-tags origin "refs/heads/$NEW_BRANCH:$NEW_REF" || fail 'Cannot fetch immutable release branch'
[[ "$(git rev-parse --verify "$NEW_REF^{commit}")" == "$TARGET" ]] || fail 'Release branch moved'
[[ "$(git rev-parse --verify "$STAGER_COMMIT:scripts/stage_immutable_ui.py")" == "$STAGER_BLOB" ]] || fail 'Reviewed stager mismatch'

echo '=== Check compatibility, published identity and actual systemd owner ==='
identity_result=0
python3 - <<'PY' || identity_result=$?
import json,os,pathlib,subprocess,urllib.request,sys
from urllib.parse import urlsplit
root=pathlib.Path.cwd().resolve()
def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()
def service(key,unit):
    return subprocess.check_output(['systemctl','--user','show',unit,'-p',key,'--value'],text=True,timeout=6).strip()
def stop(reason):
    raise SystemExit('BLOCKED: '+reason)
base,target,backend,manager,old_ref=[os.environ[key] for key in ('BASE','TARGET','BACKEND','MANAGER','OLD_REF')]
if subprocess.run(['git','merge-base','--is-ancestor',base,target],check=False).returncode:stop('Unexpected release ancestry')
actual=set(git('diff','--name-only','--no-renames',base,target,'--').splitlines())
expected={
    'frontend/public/login.html',
    'frontend/src/components/auth/SterlingPublicFrame.tsx',
    'frontend/src/styles/sterlingExperienceV3.css',
    'frontend/e2e/sterling-v3-login-acceptance.spec.ts',
}
if actual!=expected:stop('Release changes anything beyond the four intended frontend files')
with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=7) as response:
    if json.load(response).get('backend_sha')!=backend:stop('Running backend SHA changed')
s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=12))
if s.get('release_commit')==target and s.get('local_release_commit')==target and s.get('cloudflare_release_commit')==target and s.get('public_ready',{}).get('cloudflare') is True:
    print('ALREADY_PUBLISHED: '+target)
    sys.exit(10)
checks={
 'Current public release':s.get('release_commit')==base and s.get('local_release_commit')==base and s.get('cloudflare_release_commit')==base,
 'Backend verified':s.get('backend_runtime_sha')==backend and s.get('backend_process_verified') is True,
 'Web verified':s.get('manager_running') is True and s.get('gateway_running') is True,
 'Publisher identity':s.get('manager_script_kind')=='pinned' and s.get('manager_source_sha')==manager,
 'Expected enrolled branch':s.get('release_ref')==old_ref and s.get('release_auto_fetch') is False,
 'Public URL':s.get('mode')=='named' and urlsplit(s.get('cloudflare_url','')).hostname=='www.sterlinghq.me' and s.get('public_ready',{}).get('cloudflare') is True,
}
for k,v in checks.items():print(('PASS' if v else 'BLOCKED')+': '+k)
if not all(checks.values()):
    print('PRODUCTION_IDENTITY_DIAGNOSTIC:',json.dumps({
        'release_commit':s.get('release_commit'),
        'local_release_commit':s.get('local_release_commit'),
        'cloudflare_release_commit':s.get('cloudflare_release_commit'),
        'expected_previous_sha':base,
        'public_ready':(s.get('public_ready') or {}).get('cloudflare'),
        'public_error':(s.get('public_errors') or {}).get('cloudflare'),
        'tunnel_transport_diagnostic':s.get('tunnel_transport_diagnostic'),
        'mode':s.get('mode'),
        'cloudflare_url':s.get('cloudflare_url'),
        'release_ref':s.get('release_ref'),
        'backend_process_verified':s.get('backend_process_verified'),
        'release_stale':s.get('release_stale')
    },sort_keys=True))
    stop('Publisher state differs from verified baseline; no build or service change')
pid=service('MainPID','sterling-web.service')
if not pid.isdecimal() or int(pid)!=s.get('manager_pid'):stop('systemd PID mismatch')
proc=pathlib.Path('/proc')/pid
cmd=[p.decode('utf-8','replace') for p in (proc/'cmdline').read_bytes().split(b'\0') if p]
pin=root/'scripts'/f'.sterling-web-{manager}.py'
if not pin.is_file() or pin.is_symlink() or git('hash-object',str(pin))!=git('rev-parse',f'{manager}:scripts/sterling_stack.py'):
    stop('Pinned manager bytes not verified')
if (len(cmd)<3 or pathlib.Path(cmd[1])!=pin or not pathlib.Path(cmd[0]).name.startswith('python')
    or 'run' not in cmd[2:] or '--skip-build' not in cmd[2:]):
    stop('Running manager command differs')
if (proc/'cwd').resolve()!=root:stop('Manager uses different checkout')
configured=service('ExecStart','sterling-web.service')
if str(pin) not in configured or 'run' not in configured or '--skip-build' not in configured:
    stop('Systemd restart command differs')
env=root/'backend/.env'
values={}
for line in env.read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep:values[key.strip()]=value.strip().strip('"\'')
if urlsplit(values.get('STERLING_CLOUDFLARE_HOSTNAME','')).hostname!='www.sterlinghq.me':
    stop('Cloudflare hostname configuration differs')
print('PASS: Source scope, backend, manager and service identities')
PY
identity_result=${identity_result:-0}
if (( identity_result == 10 )); then exit 0; fi
(( identity_result == 0 )) || fail 'Identity checks did not complete'

[[ -f scripts/release_probe.py && ! -L scripts/release_probe.py ]] || fail 'Release probe missing'
[[ "$(git hash-object scripts/release_probe.py)" == "$(git rev-parse "$TARGET:scripts/release_probe.py")" ]] || fail 'Release probe source differs from immutable target'

echo '=== Enforce pinned backend/frontend compatibility ==='
PIN_FILE="$PWD/scripts/.sterling-web-$MANAGER.py"
python3 - "$PIN_FILE" "$TARGET" "$BACKEND" <<'PY'
import importlib.util,sys
filename,target,backend=sys.argv[1:]
spec=importlib.util.spec_from_file_location('sterling_pinned_publisher',filename)
if not spec or not spec.loader:raise SystemExit('BLOCKED: Cannot load pinned publisher')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
if not module.frontend_only_release_compatible(target,backend):
    raise SystemExit('BLOCKED: Backend/frontend compatibility failed')
print('PASS: Compatible immutable presentation')
PY

echo '=== Stage/build committed frontend without touching working tree ==='
TMP_STAGER="$(mktemp "$PWD/scripts/.pinned-signin-stage-XXXXXXXX.py")"
BACKUP=''
CONFIG_WRITTEN=0
RESTARTED=0
SUCCESS=0
cleanup(){
  rc=$?
  trap - EXIT
  if (( rc != 0 && CONFIG_WRITTEN == 1 )); then
    echo 'RECOVERY: Restoring prior web publisher enrollment' >&2
    cp -p -- "$BACKUP/env" backend/.env || true
    if (( RESTARTED == 1 )); then
      systemctl --user restart sterling-web.service || true
    fi
    echo "Recovery evidence: $BACKUP" >&2
  elif (( SUCCESS == 1 )) && [[ -n "$BACKUP" ]]; then
    rm -rf -- "$BACKUP"
  fi
  rm -f -- "$TMP_STAGER"
  exit "$rc"
}
trap cleanup EXIT
git show "$STAGER_COMMIT:scripts/stage_immutable_ui.py" > "$TMP_STAGER"
[[ "$(git hash-object "$TMP_STAGER")" == "$STAGER_BLOB" ]] || fail 'Stager altered'
python3 "$TMP_STAGER" "$TARGET" "$NEW_REF" || fail 'Isolated build failed; review .runtime/stack/isolated-stage-build.log'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BROKER_PID" ]] || fail 'Backend PID changed during staging'

echo '=== Backup web environment and activate only reviewed release ref ==='
BACKUP="$(mktemp -d "$PWD/.runtime/stack/.workspace-frozen-rollback-XXXXXXXX")"
chmod 700 "$BACKUP"
cp -p -- backend/.env "$BACKUP/env"
CONFIG_WRITTEN=1
python3 - <<'PY'
import os,pathlib,tempfile
path=pathlib.Path('backend/.env')
lines=path.read_text().splitlines(keepends=True)
values={'STERLING_PUBLISH_REF':os.environ['NEW_REF'],'STERLING_PUBLISH_FETCH':'0'}
seen=set();output=[]
for line in lines:
    key,sep,_=line.partition('=');key=key.strip()
    if sep and key in values:
        if key not in seen:output.append(f'{key}={values[key]}\n');seen.add(key)
    else:output.append(line)
if output and not output[-1].endswith('\n'):output.append('\n')
for k,v in values.items():
    if k not in seen:output.append(f'{k}={v}\n')
fd,temp=tempfile.mkstemp(prefix='.nav-publisher-',dir=path.parent)
try:
    os.fchmod(fd,0o600)
    with os.fdopen(fd,'w') as out:
        out.writelines(output);out.flush();os.fsync(out.fileno())
    os.replace(temp,path)
finally:
    if os.path.exists(temp):os.unlink(temp)
print('Updated only STERLING_PUBLISH_REF and STERLING_PUBLISH_FETCH')
PY
RESTARTED=1
systemctl --user restart sterling-web.service || fail 'Web-only restart failed'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BROKER_PID" ]] || fail 'Backend supervisor restarted'

echo '=== Verify current local and Cloudflare commit ==='
for attempt in $(seq 1 30); do
  if python3 - <<'PY'
import json,os,subprocess,sys,urllib.request
from scripts.release_probe import probe_headers
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=8))
    target=os.environ['TARGET']
    valid=(s.get('release_commit')==target
       and s.get('local_release_commit')==target
       and s.get('cloudflare_release_commit')==target
       and s.get('release_ref')==os.environ['NEW_REF']
       and s.get('release_auto_fetch') is False
       and s.get('backend_runtime_sha')==os.environ['BACKEND']
       and s.get('backend_process_verified') is True
       and s.get('manager_running') is True
       and s.get('gateway_running') is True
       and s.get('public_ready',{}).get('cloudflare') is True
       and s.get('release_stale') is False)
    if not valid:sys.exit(1)
    for url in ('http://127.0.0.1:5180/__sterling_web_health',
                'https://www.sterlinghq.me/__sterling_web_health'):
        request=urllib.request.Request(url,headers={
          'User-Agent':'Sterling-Workspace-Frozen/1',
          'Accept':'application/json',**probe_headers(url)})
        with urllib.request.urlopen(request,timeout=9) as response:
            if json.load(response).get('release_commit')!=target:sys.exit(1)
except Exception:
    sys.exit(1)
PY
  then
    [[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BROKER_PID" ]] || fail 'Backend PID changed'
    SUCCESS=1
    printf '\nPUBLISHED AND VERIFIED: %s\nPublic: https://www.sterlinghq.me\nBackend PID unchanged: %s\n' "$TARGET" "$BROKER_PID"
    exit 0
  fi
  sleep 2
done
fail 'Local/public SHA did not reach expected target; prior web config restored'
