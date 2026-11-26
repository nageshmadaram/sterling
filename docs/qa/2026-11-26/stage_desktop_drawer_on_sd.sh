#!/usr/bin/env bash
# Stage immutable desktop UI on encrypted SD; do not activate or restart services.
set -Eeuo pipefail
umask 077
cd "$HOME/Sterling"
ROOT="$PWD"
SD="/run/media/$USER/STERLING-CARD"
TARGET=b41d3902fe306d75e0c3cd3287f3fad346097da2
BASE=c8c30e39cdf85073c0dc7a14f2ff610e9bec1111
BRANCH=release/desktop-drawer-only-20261126
REF="refs/remotes/origin/$BRANCH"
STAGER=b535eca9bbcfc840f6f421404b0b447d9b925552
BLOB=e66db0d72dbc14b4c3860d3aab346cf23175f192
fail(){ echo "BLOCKED: $*" >&2; exit 2; }
[[ -d "$SD" && ! -L "$SD" ]] || fail 'Encrypted SD mount missing'
[[ "$(findmnt -rn -M "$SD" -o FSTYPE)" == ext4 ]] || fail 'Encrypted ext4 mount not active'
[[ "$(findmnt -rn -M "$SD" -o SOURCE)" == /dev/mapper/luks-17c1bab9-e406-42c8-a557-8ded198f5801 ]] || fail 'Unexpected SD mapper'
[[ "$(stat -c %d "$ROOT")" != "$(stat -c %d "$SD")" ]] || fail 'SD and root are the same filesystem'
[[ -d .runtime/stack/releases && ! -L .runtime && ! -L .runtime/stack && ! -L .runtime/stack/releases ]] || fail 'Unexpected runtime directory'
git fetch --no-tags origin "refs/heads/$BRANCH:$REF"
[[ "$(git rev-parse "$REF^{commit}")" == "$TARGET" ]] || fail 'Release moved'
[[ "$(git rev-parse "$STAGER:scripts/stage_immutable_ui.py")" == "$BLOB" ]] || fail 'Stager identity mismatch'
export TARGET BASE SD ROOT
export BACKEND_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
export WEB_PID="$(systemctl --user show sterling-web.service -p MainPID --value)"
echo '=== Direct ownership and signed release diagnostics ==='
python3 - <<'PY'
import json,os,pathlib,re,subprocess,urllib.request
from scripts.release_probe import probe_headers
root=pathlib.Path(os.environ['ROOT']).resolve()
def report(pid,kind):
    p=pathlib.Path('/proc')/str(pid)
    try:
        a=[x.decode('utf8','replace') for x in (p/'cmdline').read_bytes().split(b'\0') if x]
        cwd=(p/'cwd').resolve(strict=True)
        d={'pid':int(pid),'uid_matches':p.stat().st_uid==os.getuid(),'cwd_matches':cwd==(root/'backend' if kind=='backend' else root),'cwd':str(cwd),'executable_basename':pathlib.Path(a[0]).name if a else None}
        if kind=='backend':
            d['uvicorn_signature']=a[1:4]==['-m','uvicorn','main:app'] or (len(a)>2 and pathlib.Path(a[1]).name=='uvicorn' and a[2]=='main:app')
            d['python_signature']=bool(a and re.fullmatch(r'python(?:\d+(?:\.\d+)?)?',pathlib.Path(a[0]).name))
        else:
            path=pathlib.Path(a[1]) if len(a)>1 else pathlib.Path('.')
            d.update(script_basename=path.name,script_absolute=path.is_absolute(),script_exists=path.is_file(),script_symlink=path.is_symlink(),script_parent_matches=path.parent.resolve()==root/'scripts',run_flag='run' in a[2:],skip_build_flag='--skip-build' in a[2:])
            m=re.fullmatch(r'\.sterling-web-([a-f0-9]{40})\.py',path.name)
            if m and path.is_file():
                try:
                    git=lambda *x:subprocess.check_output(['git',*x],text=True).strip()
                    d['manager_blob_matches']=git('hash-object',str(path))==git('rev-parse',m[1]+':scripts/sterling_stack.py')
                except subprocess.SubprocessError:d['manager_blob_matches']=False
        print(kind,json.dumps(d))
    except Exception as e:print(kind,'inspection failed',type(e).__name__)
ss=subprocess.check_output(['ss','-H','-ltnp','sport = :8000'],text=True)
pids=sorted(set(re.findall(r'\bpid=(\d+),',ss)))
print('backend_listener_pids',pids)
for pid in pids:report(pid,'backend')
report(os.environ['WEB_PID'],'manager')
try:
    s=json.loads((root/'.runtime/stack/status.json').read_text())
    print('recorded',json.dumps({k:s.get(k) for k in ['manager_pid','release_commit','release_ref','local_url','mode','phase']}))
except Exception as e:print('state read failed',type(e).__name__)
for url in ['http://127.0.0.1:8000/api/v1/health/live','http://127.0.0.1:5180/__sterling_web_health','https://www.sterlinghq.me/__sterling_web_health']:
    try:
        req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'Sterling-Desktop-Release/1',**probe_headers(url)})
        with urllib.request.urlopen(req,timeout=10) as r:
            d=json.load(r);print(url,r.status,{k:d.get(k) for k in ['backend_sha','alive','release_commit','ready'] if k in d})
    except Exception as e:print(url,type(e).__name__,getattr(e,'code',''))
PY
echo '=== Build on encrypted SD, stage assets on SSD only ==='
TMP_STAGER="$(mktemp "$ROOT/scripts/.desktop-sd-stage-XXXXXXXX.py")"
trap 'rm -f -- "$TMP_STAGER"' EXIT
git show "$STAGER:scripts/stage_immutable_ui.py" > "$TMP_STAGER"
[[ "$(git hash-object "$TMP_STAGER")" == "$BLOB" ]] || fail 'Stager bytes mismatch'
PYTHONDONTWRITEBYTECODE=1 python3 - "$TMP_STAGER" <<'PY'
import importlib.util,os,pathlib,shutil,subprocess,sys,tempfile
root=pathlib.Path(os.environ['ROOT']); sd=pathlib.Path(os.environ['SD'])
target=os.environ['TARGET']; base=os.environ['BASE']
spec=importlib.util.spec_from_file_location('reviewed_stager',sys.argv[1])
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def fail(msg):raise SystemExit('BLOCKED: '+msg)
def git(*args):return subprocess.check_output(['git','-C',str(root),*args])
expected={'frontend/src/components/kite/ClassicMobileNavigation.css','frontend/src/components/kite/ClassicMobileNavigation.tsx','frontend/e2e/desktop-classic-drawer-css.spec.ts','frontend/e2e/desktop-classic-drawer.spec.ts','frontend/playwright.desktop-drawer.config.ts'}
if set(git('diff','--name-only','--no-renames',base,target).decode().splitlines())!=expected:fail('Unexpected release changes')
css='frontend/src/components/kite/ClassicMobileNavigation.css'
if not git('show',target+':'+css).startswith(git('show',base+':'+css)):fail('Mobile CSS differs')
dest=m.RELEASES/target
if dest.exists() or dest.is_symlink():
    if m.build_valid(dest,target):print('ALREADY_STAGED:',target);sys.exit(0)
    fail('Existing release is incomplete; no overwrite')
if shutil.disk_usage(sd).free<4*1024**3:fail('Encrypted SD has less than 4 GiB free')
m.require_space()
with tempfile.TemporaryDirectory(prefix='desktop-build-',dir=sd) as work:
    w=pathlib.Path(work)
    (w/'npm-cache').mkdir();(w/'tmp').mkdir()
    os.environ['npm_config_cache']=str(w/'npm-cache')
    os.environ['TMPDIR']=str(w/'tmp')
    m.archive_checkout(target,w)
    m.run_build(w/'frontend',target)
    build=w/'frontend/dist'
    if not m.build_valid(build,target):fail('Build SHA mismatch')
    size=sum(p.stat().st_size for p in build.rglob('*') if p.is_file())
    if shutil.disk_usage(m.RELEASES).free < m.MIN_FREE+size+128*1024**2:fail('SSD lacks asset space plus operating reserve')
    # Atomic publication staging is on same filesystem as the releases directory.
    # No published pointer or supervisor configuration is changed.
    with tempfile.TemporaryDirectory(prefix='.desktop-stage-',dir=m.RELEASES) as tmp:
        stage=pathlib.Path(tmp)/'verified'
        shutil.copytree(build,stage,symlinks=False)
        if not m.build_valid(stage,target):fail('Copied asset identity mismatch')
        prior=m.STATE/'published'
        if prior.is_symlink():
            prior=prior.resolve()
            if prior.parent!=m.RELEASES.resolve() or not prior.is_dir():fail('Unexpected current release pointer')
            old=prior/'assets';new=stage/'assets'
            if old.is_dir() and not old.is_symlink():
                new.mkdir(exist_ok=True)
                for file in old.iterdir():
                    if file.is_file() and not file.is_symlink() and not (new/file.name).exists():
                        os.link(file,new/file.name)
        m.require_space()
        if dest.exists() or dest.is_symlink():fail('Concurrent staging detected; not overwriting')
        stage.rename(dest)
    print('STAGED:',target,'compiled asset bytes:',size)
print('No service, publisher configuration or release pointer was changed.')
PY
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || fail 'Backend supervisor changed during staging'
[[ "$(systemctl --user show sterling-web.service -p MainPID --value)" == "$WEB_PID" ]] || fail 'Web supervisor changed during staging'
echo 'STAGED_ONLY: send ownership diagnostics; activation not attempted.'
