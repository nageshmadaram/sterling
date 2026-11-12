#!/usr/bin/env bash
# Operator-only deployment of the exact reviewed presentation release branch.
# Never restarts or alters sterling-backend.service, broker orders, keys or DB.
# Usage: bash -c "$(git show <reviewed-commit>:scripts/deploy_pinned_presentation.sh)"
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "${HOME:?}/Sterling"
ROOT="$PWD"
BRANCH='release/compatible-presentation-backend56-20261112'
EXPECTED="${STERLING_RELEASE_TARGET_SHA:?Set reviewed immutable release SHA}"
REF="refs/remotes/origin/$BRANCH"
fail() { echo "BLOCKED: $*" >&2; exit 2; }
[[ "$EXPECTED" =~ ^[a-f0-9]{40}$ ]] || fail 'release SHA not finalized'
[[ ! -L "$ROOT/scripts" && -d "$ROOT/scripts" ]] || fail 'untrusted scripts directory'
[[ ! -L backend/.env && -f backend/.env ]] || fail 'backend/.env unavailable or symlink'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || fail 'backend service not active'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || fail 'web service not active'
BE_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
WEB_PID="$(systemctl --user show sterling-web.service -p MainPID --value)"
[[ "$BE_PID" =~ ^[1-9][0-9]+$ && "$WEB_PID" =~ ^[1-9][0-9]+$ && "$WEB_PID" != "$BE_PID" ]] || fail 'invalid independent service PIDs'
[[ "$(df -Pk . | awk 'NR==2{print $4}')" =~ ^[0-9]+$ ]] || fail 'disk status unavailable'
(( $(df -Pk . | awk 'NR==2{print $4}') >= 2097152 )) || fail 'less than 2 GiB disk reserve'

# A pinned systemd manager is valid, but arbitrary other Python processes are not.
FLAGS="$(ROOT="$ROOT" WEB_PID="$WEB_PID" python3 - <<'PY'
import os,re,sys
from pathlib import Path
root=Path(os.environ['ROOT']).resolve();pid=int(os.environ['WEB_PID'])
proc=Path('/proc')/str(pid)
argv=[x.decode('utf8') for x in (proc/'cmdline').read_bytes().split(b'\x00') if x]
expected=(root/'backend/.venv/bin/python').resolve()
if len(argv)<3 or Path(argv[0]).resolve()!=expected:sys.exit('BLOCKED: unexpected web python executable')
script=Path(argv[1]); allowed=(script.name=='sterling_stack.py' or
    re.fullmatch(r'\.sterling-web-(?:[0-9a-f]{40}|[0-9a-f]{64})\.py',script.name))
if not allowed or script.is_symlink() or script.parent.resolve()!=root/'scripts' or not script.is_file():
    sys.exit('BLOCKED: unrecognized web manager')
if (proc/'cwd').resolve()!=root:sys.exit('BLOCKED: wrong checkout for web service')
flags=tuple(argv[2:]); options={('run','--skip-build'),('run','--all','--skip-build'),('run','--all')}
if flags not in options:sys.exit('BLOCKED: unreviewed manager launch options')
print(' '.join(flags))
PY
)" || fail 'web manager ownership not verified'

PREVIOUS="$(curl -fsS --max-time 8 http://127.0.0.1:5180/__sterling_web_health | python3 -c 'import json,sys; v=json.load(sys.stdin);assert v.get("ready") is True;print(v["release_commit"])')" || fail 'previous public gateway not healthy'
BE_SHA="$(curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live | python3 -c 'import json,sys;print(json.load(sys.stdin).get("backend_sha",""))')" || fail 'running backend identity not available'
[[ "$BE_SHA" =~ ^[a-f0-9]{40}$ ]] || fail 'invalid backend SHA'

# Accept a changing backend SHA only if the exact loaded source is demonstrably compatible.
git fetch --no-tags origin "refs/heads/$BRANCH:$REF"
[[ "$(git rev-parse --verify "$REF^{commit}")" == "$EXPECTED" ]] || fail 'pinned branch moved or target differs'
git merge-base --is-ancestor "$BE_SHA" "$EXPECTED" || fail 'backend not an ancestor of pinned release'
[[ "$(git hash-object scripts/serve_frontend.mjs)" == "$(git rev-parse "$EXPECTED:scripts/serve_frontend.mjs")" ]] || fail 'on-disk web gateway source differs from reviewed immutable release'

# Allow only exact reviewed backend-served templates and offline test deltas.
mapfile -d '' CHANGED_BE < <(git diff --name-only -z --no-renames "$BE_SHA" "$EXPECTED" -- backend)
for file in "${CHANGED_BE[@]}";do
 case "$file" in
   backend/app/media_templates/tv.html|backend/app/media_templates/radio.html|backend/tests/test_telegram_login_upgrade.py) ;;
   *) fail "changed backend runtime source: $file";;
 esac
done
for file in frontend/vite.config.ts frontend/buildBackendFingerprint.ts frontend/src/utils/api.ts frontend/src/appearance/preferences.ts;do
 [[ "$(git rev-parse "$BE_SHA:$file")" == "$(git rev-parse "$EXPECTED:$file")" ]] || fail "changed core client contract: $file"
done

mkdir -p "$HOME/.local/share/sterling-release-recovery"
RECOVERY="$(mktemp -d "$HOME/.local/share/sterling-release-recovery/compatible-presentation-XXXXXXXX")"
chmod 700 "$RECOVERY"
cp -p backend/.env "$RECOVERY/backend.env";chmod 600 "$RECOVERY/backend.env"
DROP_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
DROP="$DROP_DIR/zzzzzzzz-compatible-presentation-20261112.conf"
[[ ! -L "$DROP_DIR" && ! -L "$DROP" ]] || fail 'untrusted web unit drop-in path'
mkdir -p "$DROP_DIR"
if [[ -e "$DROP" ]];then
  grep -qx '# Reviewed compatible-presentation release override' "$DROP" || fail 'existing operator web override is not ours'
  cp -p "$DROP" "$RECOVERY/previous-dropin.conf"
fi
MANAGER="$ROOT/scripts/.sterling-web-$EXPECTED.py"
MANAGER_TEMP="$(mktemp "$ROOT/scripts/.compatible-manager-XXXXXXXX.py")"
STAGER_TEMP="$(mktemp "$ROOT/scripts/.compatible-stage-XXXXXXXX.py")"
ROLLBACK=0
RESTART_ATTEMPTED=0
cleanup(){
  rc=$?
  trap - EXIT
  rm -f -- "$MANAGER_TEMP" "$STAGER_TEMP"
  if (( rc != 0 && RESTART_ATTEMPTED == 0 ));then
    for file in backend/app/media_templates/tv.html backend/app/media_templates/radio.html;do
      if [[ -f "$RECOVERY/$file" ]];then
        cp -p "$RECOVERY/$file" "$file" || true
      fi
    done
  fi
  if (( rc != 0 && ROLLBACK == 1 ));then
    cp -p "$RECOVERY/backend.env" backend/.env || true
    if [[ -f "$RECOVERY/previous-dropin.conf" ]];then
      cp -p "$RECOVERY/previous-dropin.conf" "$DROP" || true
    else
      rm -f -- "$DROP" || true
    fi
    systemctl --user daemon-reload || true
    echo 'Pre-restart presentation configuration restored.' >&2
  fi
  if (( rc != 0 ));then echo "Recovery directory: $RECOVERY" >&2;fi
  exit "$rc"
}
trap cleanup EXIT

git show "$EXPECTED:scripts/sterling_stack.py" > "$MANAGER_TEMP"
git show "$EXPECTED:scripts/stage_immutable_ui.py" > "$STAGER_TEMP"
[[ "$(git hash-object "$MANAGER_TEMP")" == "$(git rev-parse "$EXPECTED:scripts/sterling_stack.py")" ]] || fail 'manager blob mismatch'
[[ "$(git hash-object "$STAGER_TEMP")" == "$(git rev-parse "$EXPECTED:scripts/stage_immutable_ui.py")" ]] || fail 'stager blob mismatch'

# Build committed frontend in a separate workspace; no release pointer changes.
if [[ -e "$MANAGER" || -L "$MANAGER" ]];then
 [[ ! -L "$MANAGER" ]] && cmp -s "$MANAGER" "$MANAGER_TEMP" || fail 'existing manager mismatch'
else
 install -m 600 "$MANAGER_TEMP" "$MANAGER"
fi
STERLING_STAGE_REF="$REF" python3 "$STAGER_TEMP" "$EXPECTED"

# Replace only the two reviewed HTML templates if they are exactly at the
# running backend's old blob. Never overwrite local operator changes.
for file in backend/app/media_templates/tv.html backend/app/media_templates/radio.html;do
  [[ -f "$file" && ! -L "$file" ]] || fail "template not regular: $file"
  old="$(git rev-parse "$BE_SHA:$file")"
  new="$(git rev-parse "$EXPECTED:$file")"
  if [[ "$(git hash-object "$file")" == "$new" ]];then continue;fi
  [[ "$(git hash-object "$file")" == "$old" ]] || fail "unreviewed local template edit: $file"
  mkdir -p "$RECOVERY/$(dirname "$file")"
  cp -p "$file" "$RECOVERY/$file"
  tmp="$(mktemp "$(dirname "$file")/.approved-media-XXXXXXXX.html")"
  git show "$EXPECTED:$file" > "$tmp"
  [[ "$(git hash-object "$tmp")" == "$new" ]] || fail 'template source mismatch'
  chmod --reference="$file" "$tmp"
  mv -f "$tmp" "$file"
done

# Re-evaluate all live and immutable source gates AFTER staging/template installation.
TARGET="$EXPECTED" BACKEND="$BE_SHA" SOURCE="$MANAGER_TEMP" backend/.venv/bin/python - <<'PY'
import importlib.util,json,os,sys,urllib.request
spec=importlib.util.spec_from_file_location('reviewed_compatible_publisher',os.environ['SOURCE'])
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
backend=module.backend_runtime_sha()
if backend!=os.environ['BACKEND']:sys.exit('BLOCKED: running backend SHA changed')
with urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=8) as response:
 health=json.load(response)
if health.get('live_execution') is not False or health.get('status')!='ok':
 sys.exit('BLOCKED: broker live execution safety unknown')
if not module._verified_running_mfa_gateway():
 sys.exit('BLOCKED: live MFA gateway challenge proof unavailable')
if not module.frontend_only_release_compatible(os.environ['TARGET'],backend):
 sys.exit('BLOCKED: runtime frontend/backend compatibility refused')
print('PASS: backend runtime identity, controls, media, gateway and source proof')
PY
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" ]] || fail 'backend PID changed'

# Update exactly two presentation enrollment settings. All other env values preserved.
ROLLBACK=1
REF="$REF" python3 - <<'PY'
import os,tempfile
from pathlib import Path
p=Path('backend/.env');wanted={'STERLING_PUBLISH_REF':os.environ['REF'],'STERLING_PUBLISH_FETCH':'0'}
lines=p.read_text().splitlines(keepends=True);out=[];seen=set()
for line in lines:
 key,sep,_=line.strip().partition('=')
 if sep and key in wanted:
  if key not in seen:out.append(f'{key}={wanted[key]}\n');seen.add(key)
 else:out.append(line)
if out and not out[-1].endswith('\n'):out.append('\n')
for key,value in wanted.items():
 if key not in seen:out.append(f'{key}={value}\n')
fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.compatible-env-')
try:
 os.fchmod(fd,0o600)
 with os.fdopen(fd,'w') as f:
  f.writelines(out);f.flush();os.fsync(f.fileno())
 os.replace(tmp,p)
finally:Path(tmp).unlink(missing_ok=True)
PY
TEMP_DROP="$(mktemp "$DROP_DIR/.compatible-dropin-XXXXXXXX.conf")"
{
 echo '# Reviewed compatible-presentation release override'
 echo '[Service]'
 echo 'ExecStart='
 printf 'ExecStart=%s/backend/.venv/bin/python %s %s\n' "$ROOT" "$MANAGER" "$FLAGS"
} > "$TEMP_DROP"
chmod 600 "$TEMP_DROP"
mv -f "$TEMP_DROP" "$DROP"
systemctl --user daemon-reload
systemctl --user show sterling-web.service -p ExecStart --value | grep -Fq "$MANAGER" || fail 'web unit override not loaded'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" ]] || fail 'backend PID changed before web restart'

# The manager owns its lock; web-only service restart prevents second publisher.
ROLLBACK=0
RESTART_ATTEMPTED=1
echo "Restarting web presentation only; backend PID $BE_PID preserved."
systemctl --user restart sterling-web.service
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" ]] || fail 'backend PID changed unexpectedly'

# Require actual local and public commit identity, not just a successful build.
for ((i=1;i<=48;i++));do
 live="$(curl -fsS --max-time 5 http://127.0.0.1:5180/__sterling_web_health 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("release_commit",""))' 2>/dev/null)" || live=''
 [[ "$live" == "$EXPECTED" ]] && break
 sleep 5
done
[[ "${live:-}" == "$EXPECTED" ]] || { ./sterling.sh status || true; fail 'local web release not verified; previous UI retained when publisher blocks'; }
for ((i=1;i<=15;i++));do
 remote="$(curl -fsS --max-time 12 -H 'Cache-Control: no-cache' https://www.sterlinghq.me/__sterling_web_health 2>/dev/null | python3 -c 'import json,sys;v=json.load(sys.stdin);print(v.get("release_commit","") if v.get("ready") is True else "")' 2>/dev/null)" || remote=''
 [[ "$remote" == "$EXPECTED" ]] && break
 sleep 5
done
[[ "${remote:-}" == "$EXPECTED" ]] || fail 'public Cloudflare release SHA not verified'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BE_PID" ]] || fail 'backend PID changed after publication'
echo "VERIFIED: public and local frontend $EXPECTED"
echo "Running broker backend unchanged: $BE_SHA (PID $BE_PID)"
echo "Prior published frontend: $PREVIOUS"
echo "Private recovery files: $RECOVERY"
