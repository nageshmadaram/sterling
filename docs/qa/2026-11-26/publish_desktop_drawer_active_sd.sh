#!/usr/bin/env bash
# Operator-authorized frontend-only release; full regression and independent review waived.
# Preserve all tracked source, backend process and trading controls.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
unset PYTHONOPTIMIZE
SD="/run/media/$USER/STERLING-CARD"
[[ "$(findmnt -rn -M "$SD" -o SOURCE)" == /dev/mapper/luks-17c1bab9-e406-42c8-a557-8ded198f5801 ]] || { echo 'BLOCKED: active encrypted SD not mounted'; exit 2; }
[[ "$(findmnt -rn -M "$SD" -o FSTYPE)" == ext4 ]] || { echo 'BLOCKED: SD filesystem mismatch'; exit 2; }
cd "$SD/Sterling"
[[ "$(pwd -P)" == "$SD/Sterling" ]] || { echo 'BLOCKED: checkout path mismatch'; exit 2; }
export PREBUILT_SOURCE="$HOME/Sterling/.runtime/stack/releases"
BASE=c8c30e39cdf85073c0dc7a14f2ff610e9bec1111
TARGET=b41d3902fe306d75e0c3cd3287f3fad346097da2
BRANCH=release/desktop-drawer-only-20261126
NEW_REF="refs/remotes/origin/$BRANCH"
PROBE_BLOB=da8279acfc78694c72e27f24bd65e754b5079cc2
export BASE TARGET NEW_REF
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
pid(){ systemctl --user show "$1" -p MainPID --value; }
[[ -d scripts && ! -L scripts && -f backend/.env && ! -L backend/.env ]] || fail 'Checkout or environment invalid'
[[ -d .runtime/stack && ! -L .runtime && ! -L .runtime/stack ]] || fail 'Runtime directory invalid'
systemctl --user is-active --quiet sterling-backend.service || fail 'Backend inactive'
systemctl --user is-active --quiet sterling-web.service || fail 'Web inactive'
BACKEND_PID="$(pid sterling-backend.service)"
WEB_PID="$(pid sterling-web.service)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ && "$WEB_PID" =~ ^[1-9][0-9]*$ ]] || fail 'Service identity unavailable'
export BACKEND_PID WEB_PID
free="$(df -Pk .runtime/stack | awk 'NR==2{print $4}')"
[[ "$free" =~ ^[0-9]+$ ]] && (( free >= 2097152 )) || fail 'Under 2 GiB free'
git fetch --no-tags origin "refs/heads/$BRANCH:$NEW_REF"
[[ "$(git rev-parse --verify "$NEW_REF^{commit}")" == "$TARGET" ]] || fail 'Release ref moved'
[[ -f scripts/release_probe.py && ! -L scripts/release_probe.py && "$(git hash-object scripts/release_probe.py)" == "$PROBE_BLOB" ]] || fail 'Installed release probe mismatch'
mkdir -p -m 700 .runtime/maintenance-evidence
[[ ! -L .runtime/maintenance-evidence ]] || fail 'Unsafe evidence location'
EVIDENCE="$(mktemp -d "$PWD/.runtime/maintenance-evidence/desktop-publish-XXXXXXXX")"
export EVIDENCE
echo "EVIDENCE=$EVIDENCE"
# No full application tests here. Verify release scope, actual backend and
# existing pinned publisher, then invoke its unmodified compatibility gate.
python3 - <<'PY'
import json,os,pathlib,re,subprocess,sys,urllib.request
from urllib.parse import urlsplit
from scripts.release_probe import probe_headers
root=pathlib.Path.cwd().resolve()
base,target,new_ref=[os.environ[k] for k in ('BASE','TARGET','NEW_REF')]
def stop(msg):raise SystemExit('BLOCKED: '+msg)
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
def read(url):
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'Sterling-Desktop-Release/1',**probe_headers(url)})
    with urllib.request.urlopen(req,timeout=10) as r:return json.load(r)
if subprocess.run(['git','merge-base','--is-ancestor',base,target]).returncode:stop('Release ancestry mismatch')
expected={'frontend/src/components/kite/ClassicMobileNavigation.css','frontend/src/components/kite/ClassicMobileNavigation.tsx','frontend/e2e/desktop-classic-drawer-css.spec.ts','frontend/e2e/desktop-classic-drawer.spec.ts','frontend/playwright.desktop-drawer.config.ts'}
if set(git('diff','--name-only','--no-renames',base,target).splitlines())!=expected:stop('Unexpected release diff')
css='frontend/src/components/kite/ClassicMobileNavigation.css'
def blob(sha,p):return subprocess.check_output(['git','show',sha+':'+p])
old,new=blob(base,css),blob(target,css)
if not new.startswith(old) or b'@media (width > 900px)' not in new[len(old):]:stop('Mobile CSS not preserved')
s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=20))
backend=read('http://127.0.0.1:8000/api/v1/health/live').get('backend_sha')
if not isinstance(backend,str) or not re.fullmatch('[a-f0-9]{40}',backend) or s.get('backend_runtime_sha')!=backend or s.get('backend_process_verified') is not True:stop('Backend identity unavailable')
if not (s.get('manager_running') is True and s.get('gateway_running') is True and s.get('mode')=='named' and urlsplit(s.get('cloudflare_url','')).hostname=='www.sterlinghq.me' and (s.get('public_ready') or {}).get('cloudflare') is True):stop('Public web publisher not verified')
current=s.get('release_commit')
if current not in (base,target) or s.get('local_release_commit')!=current or s.get('cloudflare_release_commit')!=current:stop('Actual published frontend differs from pinned base; refusing downgrade')
for url in ('http://127.0.0.1:5180/__sterling_web_health','https://www.sterlinghq.me/__sterling_web_health'):
    if read(url).get('release_commit')!=current:stop('Live health identity differs')
if current==target:
    if s.get('release_ref')!=new_ref or s.get('release_auto_fetch') is not False or s.get('release_stale') is not False:stop('Target live but frozen publisher enrollment differs')
    (pathlib.Path(os.environ['EVIDENCE'])/'already').touch()
    print('ALREADY_PUBLISHED: '+target)
    sys.exit(0)
old_ref=s.get('release_ref')
if not isinstance(old_ref,str) or not re.fullmatch(r'refs/remotes/origin/release/[A-Za-z0-9._/-]+',old_ref) or git('rev-parse','--verify',old_ref+'^{commit}')!=base or s.get('release_auto_fetch') is not False:stop('Existing publisher not pinned to baseline')
manager=s.get('manager_source_sha')
if s.get('manager_script_kind')!='pinned' or not isinstance(manager,str) or not re.fullmatch('[a-f0-9]{40}',manager):stop('Existing manager is not immutable')
pin=root/'scripts'/f'.sterling-web-{manager}.py'
if not pin.is_file() or pin.is_symlink() or git('hash-object',str(pin))!=git('rev-parse',manager+':scripts/sterling_stack.py'):stop('Manager blob mismatch')
pid=os.environ['WEB_PID']
if s.get('manager_pid')!=int(pid):stop('Web PID mismatch')
proc=pathlib.Path('/proc')/pid
cmd=[x.decode('utf8','replace') for x in (proc/'cmdline').read_bytes().split(b'\0') if x]
if len(cmd)<3 or pathlib.Path(cmd[1])!=pin or not pathlib.Path(cmd[0]).name.startswith('python') or 'run' not in cmd[2:] or '--skip-build' not in cmd[2:] or (proc/'cwd').resolve()!=root:stop('Actual manager command mismatch')
entry=subprocess.check_output(['systemctl','--user','show','sterling-web.service','-p','ExecStart','--value'],text=True)
if str(pin) not in entry or 'run' not in entry or '--skip-build' not in entry:stop('Restart command mismatch')
import importlib.util
spec=importlib.util.spec_from_file_location('sterling_pinned_publisher',pin)
if not spec or not spec.loader:stop('Cannot load existing manager')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
if not module.frontend_only_release_compatible(target,backend):stop('Existing compatibility gate rejected target')
data={'backend':backend,'manager':manager,'old_ref':old_ref}
(pathlib.Path(os.environ['EVIDENCE'])/'identity.json').write_text(json.dumps(data))
print('PASS: immutable release scope, mobile bytes, live identity and existing compatibility gate')
PY
if [[ -f "$EVIDENCE/already" ]]; then exit 0; fi
CONFIG_WRITTEN=0
SUCCESS=0
cleanup(){
  rc=$?
  trap - EXIT
  if (( CONFIG_WRITTEN == 1 && SUCCESS == 0 )); then
    echo 'RECOVERY: reverting publisher enrollment only' >&2
    if [[ -f "$EVIDENCE/env.after.sha" && "$(sha256sum backend/.env | cut -d' ' -f1)" == "$(cat "$EVIDENCE/env.after.sha")" ]]; then
      cp -p "$EVIDENCE/env.before" backend/.env && systemctl --user restart sterling-web.service || echo 'BLOCKED: automatic rollback failed; inspect local recovery evidence' >&2
    else
      echo 'BLOCKED: environment changed concurrently; refusing to overwrite; inspect recovery evidence' >&2
    fi
  fi
  if (( SUCCESS == 1 )); then rm -f -- "$EVIDENCE/env.before"; fi
  echo "DEPLOY_EXIT=$rc EVIDENCE=$EVIDENCE"
  exit "$rc"
}
trap cleanup EXIT
echo '=== Transfer existing immutable build to active SD release store; no npm ==='
python3 - <<'PY'
import hashlib,json,os,pathlib,shutil,tempfile
root=pathlib.Path.cwd()
target=os.environ['TARGET']; base=os.environ['BASE']
source_root=pathlib.Path(os.environ['PREBUILT_SOURCE'])
source=source_root/target
releases=root/'.runtime/stack/releases'
dest=releases/target
def stop(msg):raise SystemExit('BLOCKED: '+msg)
def manifest_ok(p):
    if p.is_symlink() or not p.is_dir():return False
    try:
        for name,key in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
            f=p/name
            if not f.is_file() or f.is_symlink() or json.loads(f.read_text()).get(key)!=target:return False
        return (p/'index.html').is_file() and not (p/'index.html').is_symlink()
    except (OSError,ValueError):return False
def inventory(p):
    d={}
    for x in p.rglob('*'):
        if x.is_symlink():stop('Unexpected asset symlink')
        if x.is_dir():continue
        if not x.is_file():stop('Unexpected asset file type')
        with x.open('rb') as h:d[str(x.relative_to(p))]=(x.stat().st_size,hashlib.file_digest(h,'sha256').hexdigest())
    return d
if not releases.is_dir() or releases.is_symlink():stop('Invalid active release directory')
if not manifest_ok(source):stop('SSD prebuilt target missing or invalid')
if source_root.is_symlink() or source_root.resolve()!=source_root:stop('Unexpected SSD source path')
if source.stat().st_dev==releases.stat().st_dev:stop('Expected distinct SSD and SD filesystems')
expected=inventory(source)
if not expected:stop('Empty prebuilt target')
if dest.exists() or dest.is_symlink():
    if not manifest_ok(dest):stop('Incomplete target exists; refusing overwrite')
    actual=inventory(dest)
    if any(actual.get(k)!=v for k,v in expected.items()):stop('Existing target differs from verified SSD build')
    print('ALREADY_STAGED:',target)
else:
    size=sum(v[0] for v in expected.values())
    if shutil.disk_usage(releases).free<2*1024**3+size+128*1024**2:stop('Insufficient SD operating reserve')
    with tempfile.TemporaryDirectory(prefix='.desktop-import-',dir=releases) as tmp:
        stage=pathlib.Path(tmp)/'verified'
        shutil.copytree(source,stage,symlinks=False)
        if inventory(stage)!=expected or not manifest_ok(stage):stop('Copied build differs from SSD source')
        pointer=root/'.runtime/stack/published'
        if not pointer.is_symlink() or pointer.resolve()!=releases.resolve()/base:stop('Current published pointer not at verified base')
        old=pointer.resolve()/'assets'; fresh=stage/'assets'
        if old.is_dir() and not old.is_symlink():
            fresh.mkdir(exist_ok=True)
            for f in old.iterdir():
                if f.is_file() and not f.is_symlink() and not (fresh/f.name).exists():
                    os.link(f,fresh/f.name)
        if dest.exists() or dest.is_symlink():stop('Concurrent target staging')
        stage.rename(dest)
    print('STAGED ON ACTIVE SD:',target,'source bytes:',size)
PY
[[ "$(pid sterling-backend.service)" == "$BACKEND_PID" && "$(pid sterling-web.service)" == "$WEB_PID" ]] || fail 'Service changed during staging'
# Recheck actual staged identities and enrollment immediately before activation.
python3 - <<'PY'
import json,os,pathlib,subprocess,urllib.request
e=pathlib.Path(os.environ['EVIDENCE'])
identity=json.loads((e/'identity.json').read_text())
target=os.environ['TARGET']; p=pathlib.Path('.runtime/stack/releases')/target
assert p.is_dir() and not p.is_symlink() and (p/'index.html').is_file() and not (p/'index.html').is_symlink()
for name,key in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
    f=p/name;assert f.is_file() and not f.is_symlink() and json.loads(f.read_text()).get(key)==target
s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=20))
assert all(s.get(k)==os.environ['BASE'] for k in ('release_commit','local_release_commit','cloudflare_release_commit'))
assert s.get('release_ref')==identity['old_ref'] and s.get('release_auto_fetch') is False
assert s.get('manager_source_sha')==identity['manager'] and s.get('manager_pid')==int(os.environ['WEB_PID'])
assert s.get('backend_runtime_sha')==identity['backend'] and s.get('backend_process_verified') is True
print('PASS: immutable build identities and unchanged publisher state')
PY
cp -p -- backend/.env "$EVIDENCE/env.before"
CONFIG_WRITTEN=1
python3 - <<'PY'
import hashlib,os,pathlib,tempfile,json
p=pathlib.Path('backend/.env'); e=pathlib.Path(os.environ['EVIDENCE'])
before=(e/'env.before').read_bytes()
if p.read_bytes()!=before:raise SystemExit('BLOCKED: concurrent environment change')
lines=before.decode('utf8').splitlines(keepends=True)
identity=json.loads((e/'identity.json').read_text())
current={}
for line in lines:
    k,sep,v=line.partition('=')
    if sep:current[k.strip()]=v.strip().strip('\"\'')
if current.get('STERLING_PUBLISH_REF')!=identity['old_ref'] or current.get('STERLING_PUBLISH_FETCH')!='0':raise SystemExit('BLOCKED: on-disk publisher enrollment differs')
values={'STERLING_PUBLISH_REF':os.environ['NEW_REF'],'STERLING_PUBLISH_FETCH':'0'}
seen=set(); output=[]
for line in lines:
    key,sep,_=line.partition('=');key=key.strip()
    if sep and key in values:
        if key not in seen:output.append(f'{key}={values[key]}\n');seen.add(key)
    else:output.append(line)
if output and not output[-1].endswith('\n'):output.append('\n')
for k,v in values.items():
    if k not in seen:output.append(f'{k}={v}\n')
data=''.join(output).encode()
(e/'env.after.sha').write_text(hashlib.sha256(data).hexdigest())
fd,tmp=tempfile.mkstemp(prefix='.desktop-publisher-',dir=p.parent)
try:
    os.fchmod(fd,0o600)
    with os.fdopen(fd,'wb') as out:out.write(data);out.flush();os.fsync(out.fileno())
    if p.read_bytes()!=before:raise SystemExit('BLOCKED: concurrent environment change')
    os.replace(tmp,p)
finally:
    if os.path.exists(tmp):os.unlink(tmp)
print('Updated only frozen web release enrollment keys')
PY
systemctl --user restart sterling-web.service || fail 'Web-only restart failed'
for attempt in $(seq 1 30); do
  [[ "$(pid sterling-backend.service)" == "$BACKEND_PID" ]] || fail 'Backend PID changed'
  if python3 - <<'PY'
import json,os,pathlib,subprocess,sys,urllib.request
from scripts.release_probe import probe_headers
identity=json.loads((pathlib.Path(os.environ['EVIDENCE'])/'identity.json').read_text())
target=os.environ['TARGET']
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],text=True,timeout=15))
    assert all(s.get(k)==target for k in ('release_commit','local_release_commit','cloudflare_release_commit'))
    assert s.get('release_ref')==os.environ['NEW_REF'] and s.get('release_auto_fetch') is False and s.get('release_stale') is False
    assert s.get('backend_runtime_sha')==identity['backend'] and s.get('backend_process_verified') is True
    assert s.get('manager_source_sha')==identity['manager'] and s.get('manager_running') is True and s.get('gateway_running') is True
    assert (s.get('public_ready') or {}).get('cloudflare') is True
    for url in ('http://127.0.0.1:5180/__sterling_web_health','https://www.sterlinghq.me/__sterling_web_health'):
        req=urllib.request.Request(url,headers={'User-Agent':'Sterling-Desktop-Release/1','Accept':'application/json',**probe_headers(url)})
        with urllib.request.urlopen(req,timeout=10) as r:assert json.load(r).get('release_commit')==target
except Exception:sys.exit(1)
PY
  then
    [[ "$(pid sterling-backend.service)" == "$BACKEND_PID" ]] || fail 'Backend PID changed'
    SUCCESS=1
    printf 'PUBLISHED AND VERIFIED: %s\nBackend PID unchanged: %s\nhttps://www.sterlinghq.me/\n' "$TARGET" "$BACKEND_PID"
    exit 0
  fi
  sleep 2
done
fail 'Public or local identity did not reach target'
