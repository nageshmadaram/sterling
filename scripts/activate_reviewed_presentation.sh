#!/usr/bin/env bash
# Activate a SHA-pinned, reviewed presentation manager against origin/main.
# Web-only service restart; never touch trading service, orders, databases or tunnels directly.
set -Eeuo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
ROOT="$(pwd -P)"
cd "$ROOT"
umask 077
source "$ROOT/scripts/web_release_lock.sh"
sterling_web_release_lock
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
TARGET="${1:?usage: activate_reviewed_presentation.sh <reviewed target SHA>}"
stop() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] || stop 'invalid commit identity'
[[ "$(git rev-parse origin/main)" == "$TARGET" ]] || stop 'origin/main advanced during release'
[[ -f backend/.env && ! -L backend/.env ]] || stop 'backend/.env not a regular file'
[[ -d scripts && ! -L scripts ]] || stop 'scripts directory not trusted'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || stop 'trading backend service inactive'
[[ "$(timeout 20s systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || stop 'web supervisor service inactive'
# Check both current service executable and named tunnel contract before altering anything.
[[ "$(timeout 20s systemctl --user show sterling-web.service -p MainPID --value)" =~ ^[1-9][0-9]*$ ]] || stop 'missing web service process ID'
BACKEND_PID="$(timeout 20s systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ ]] || stop 'missing backend supervisor process ID'
current_command="$(timeout 20s systemctl --user show sterling-web.service -p ExecStart --value)"
[[ "$current_command" == *"$ROOT/scripts/"* && "$current_command" == *' run '* ]] || stop 'unrecognized web manager ExecStart; cannot safely replace'

read_status() { timeout 20s ./sterling.sh status; }
status="$(read_status)" || stop 'unable to inspect current presentation state'
CURRENT_STATUS="$status" ROOT="$ROOT" TARGET_SHA="$TARGET" python3 - <<'PY' || stop 'named tunnel or web-manager ownership preflight failed'
import json, os, pathlib, sys
from urllib.parse import urlsplit
s=json.loads(os.environ['CURRENT_STATUS'])
def reject(reason):
    print('Web activation preflight: '+reason, file=sys.stderr)
    sys.exit(1)

if s.get('manager_running') is not True or s.get('gateway_running') is not True:
    reject('MANAGER_OR_GATEWAY_UNVERIFIED')
phase=s.get('phase')
def recovery_backend_verified():
    # Publication can be repairing a stale frontend whose public health is
    # already unavailable. Verify the owned backend and exact immutable
    # contracts instead of requiring the broken publication to be healthy.
    import re, subprocess
    target=os.environ.get('TARGET_SHA','')
    backend=s.get('backend_runtime_sha','')
    if not (re.fullmatch(r'[a-f0-9]{40}',target)
            and isinstance(backend,str) and re.fullmatch(r'[a-f0-9]{40}',backend)
            and s.get('release_target_commit')==target
            and s.get('backend_ready') is True
            and s.get('backend_process_verified') is True):
        return False
    try:
        for sha in (backend,target):
            subprocess.run(['git','cat-file','-e',sha+'^{commit}'],cwd=os.environ['ROOT'],
                           check=True,capture_output=True,timeout=10)
        return subprocess.run(['git','diff','--quiet',backend,target,'--','backend',
            'scripts/serve_frontend.mjs','frontend/vite.config.ts',
            'frontend/buildBackendFingerprint.ts','frontend/src/utils/api.ts',
            'frontend/src/appearance/preferences.ts'],cwd=os.environ['ROOT'],
            capture_output=True,timeout=10).returncode==0
    except (OSError,subprocess.SubprocessError):
        return False

if phase in {'connecting','reconnecting'} and recovery_backend_verified():
    pass
elif phase=='connecting':
    # The tunnel reconnect loop can set this phase before the status command
    # completes its own live listener and signed local/public identity probes.
    # Only accept that transition when both probes attest the same old release.
    import re
    local=s.get('local_release_commit')
    if not (isinstance(local,str) and re.fullmatch(r'[a-f0-9]{40}',local)
            and local==s.get('release_commit')==s.get('cloudflare_release_commit')
            and s.get('urls_consistent') is True
            and (s.get('public_ready') or {}).get('cloudflare') is True
            and s.get('backend_ready') is True
            and s.get('backend_process_verified') is True):
        reject('CONNECTING_WITHOUT_VERIFIED_RELEASE_AND_BACKEND')
elif phase not in {'ready','degraded'}:
    reject('UNSUPPORTED_MANAGER_PHASE')
if s.get('manager_script_kind') not in {'pinned','canonical'}:
    reject('MANAGER_SOURCE_UNVERIFIED')
if s.get('mode') != 'named' or not s.get('cloudflare_url'):
    reject('NAMED_TUNNEL_UNVERIFIED')
name=urlsplit(s['cloudflare_url']).hostname
if not name or name != 'www.sterlinghq.me':
    reject('UNEXPECTED_PUBLIC_HOSTNAME')
values={}
for line in (pathlib.Path(os.environ['ROOT'])/'backend/.env').read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep: values[key.strip()]=value.strip().strip('"\'')
configured=values.get('STERLING_CLOUDFLARE_HOSTNAME','')
if urlsplit(configured).hostname != name:
    reject('CONFIGURED_HOSTNAME_MISMATCH')  # Named site must remain configured across restarts.
PY

# An old manager can continually republish its old pinned ref after any
# one-shot promotion. Change its *presentation-only* systemd entrypoint to
# an immutable audited script and enroll origin/main without touching backend.
SOURCE_BLOB="$(git rev-parse --verify "$TARGET:scripts/sterling_stack.py")" || stop 'reviewed manager missing'
PIN="$ROOT/scripts/.sterling-web-$TARGET.py"
if [[ ! -e "$PIN" ]]; then
  temp="$(mktemp "$ROOT/scripts/.sterling-web-stage-XXXXXXXX.py")"
  trap 'rm -f "$temp"' EXIT
  git show "$TARGET:scripts/sterling_stack.py" > "$temp"
  [[ "$(git hash-object "$temp")" == "$SOURCE_BLOB" ]] || stop 'manager source does not match immutable Git blob'
  python3 - "$temp" <<'PY'
import ast, pathlib, sys
ast.parse(pathlib.Path(sys.argv[1]).read_text())
PY
  chmod 600 "$temp"
  mv -n "$temp" "$PIN"
  trap - EXIT
fi
[[ ! -L "$PIN" && -f "$PIN" ]] || stop 'reviewed pinned manager is not a regular file'
[[ "$(git hash-object "$PIN")" == "$SOURCE_BLOB" ]] || stop 'pinned manager content mismatch'

# Resolve the complete effective drop-in precedence and preserve startup flags
# before changing .env or service configuration. The stable slot never grows.
DROPIN_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
mkdir -p "$DROPIN_DIR"
ACTIVE_DROPINS="$(timeout 20s systemctl --user show sterling-web.service -p DropInPaths --value)"
PLAN="$(python3 scripts/web_entrypoint.py plan "$ROOT" "$PIN" "$current_command" "$DROPIN_DIR" "$ACTIVE_DROPINS")" ||
  stop 'web entrypoint plan refused; no configuration changed'
mapfile -t PLAN_LINES <<< "$PLAN"
[[ "${#PLAN_LINES[@]}" == 2 ]] || stop 'invalid web entrypoint plan'
DROPIN="${PLAN_LINES[0]}"
EXPECTED_ARGV="${PLAN_LINES[1]}"
# Preserve exact existing configuration in private evidence until activation
# succeeds; do not replace unrelated changes during a failed rollback.
ROLLBACK="$(mktemp -d "$ROOT/.runtime/stack/.web-activation-XXXXXXXX")"
chmod 700 "$ROLLBACK"
cp -p backend/.env "$ROLLBACK/env.before"
HAD_DROPIN=0
if [[ -f "$DROPIN" ]]; then
  HAD_DROPIN=1
  cp -p "$DROPIN" "$ROLLBACK/dropin.before"
fi
DROPIN_ACTIVATED=0
WEB_RESTART_ATTEMPTED=0
ENV_ATTEMPTED=0
cleanup_activation() {
  result=$?
  trap - EXIT
  if (( result != 0 )); then
    if (( ENV_ATTEMPTED == 1 )); then
      if [[ -f "$ROLLBACK/env.after" ]] && cmp -s backend/.env "$ROLLBACK/env.after"; then
        temp="$(mktemp "$ROOT/backend/.env.rollback.XXXXXXXX")"
        if cp -p "$ROLLBACK/env.before" "$temp" && mv -f "$temp" backend/.env; then
          echo 'Previous publisher enrollment restored.' >&2
        else
          rm -f "$temp"
          echo 'BLOCKED: publisher environment restoration failed; inspect private evidence.' >&2
        fi
      elif ! cmp -s backend/.env "$ROLLBACK/env.before"; then
        echo 'BLOCKED: publisher environment changed; refusing to overwrite unrelated edits.' >&2
      fi
    fi
    if (( DROPIN_ACTIVATED == 1 )); then
      echo 'Web-only manager activation failed; restoring previous entrypoint.' >&2
      if cmp -s "$DROPIN" "$ROLLBACK/dropin.installed"; then
        if (( HAD_DROPIN == 1 )); then
          cp -p -- "$ROLLBACK/dropin.before" "$DROPIN" || echo 'Drop-in restore failed' >&2
        else
          rm -f -- "$DROPIN" || echo 'Drop-in removal failed' >&2
        fi
      else
        echo 'BLOCKED: web drop-in changed; refusing to overwrite unrelated edits.' >&2
      fi
      timeout 30s systemctl --user daemon-reload || true
      if (( WEB_RESTART_ATTEMPTED == 1 )); then
        timeout 30s systemctl --user restart --no-block sterling-web.service || true
      fi
    fi
    echo "Private rollback evidence retained: $ROLLBACK" >&2
  else
    rm -rf -- "$ROLLBACK"
  fi
  if [[ -n "${TMP_DROP:-}" ]]; then rm -f -- "$TMP_DROP"; fi
  exit "$result"
}
trap cleanup_activation EXIT
echo 'Web activation: enrolling verified frontend ref.'
ENV_ATTEMPTED=1
timeout 90s bash scripts/enable_remote_ui_updates.sh >/dev/null
cp -p backend/.env "$ROLLBACK/env.after"
TMP_DROP="$(mktemp "$DROPIN_DIR/.reviewed-web-XXXXXXXX.tmp")"
{
  echo '# Sterling managed canonical web entrypoint'
  echo '[Service]'
  echo 'ExecStart='
  printf 'ExecStart=%s\n' "$EXPECTED_ARGV"
} > "$TMP_DROP"
cp -p "$TMP_DROP" "$ROLLBACK/dropin.installed"
chmod 600 "$TMP_DROP"
mv -f "$TMP_DROP" "$DROPIN"
DROPIN_ACTIVATED=1
timeout 30s systemctl --user daemon-reload
loaded_command="$(timeout 20s systemctl --user show sterling-web.service -p ExecStart --value)"
if ! python3 scripts/web_entrypoint.py check "$ROOT" "$PIN" "$loaded_command" "$DROPIN_DIR" "$ACTIVE_DROPINS" --expected "$EXPECTED_ARGV"; then
  systemctl --user show sterling-web.service -p FragmentPath -p DropInPaths
  stop 'reviewed web service override was not loaded; inspect precedence, backend unchanged'
fi

printf 'Activating reviewed web manager %s (trading backend unchanged)\n' "${TARGET:0:12}"
WEB_RESTART_ATTEMPTED=1
timeout 30s systemctl --user restart --no-block sterling-web.service || stop 'web-only restart failed; inspect journalctl --user -u sterling-web.service'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || stop 'backend supervisor PID changed unexpectedly; verify broker health'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || stop 'backend service no longer active'

# The new supervisor must have loaded the reviewed manager and origin/main
# enrollment before the caller attempts any one-shot promotion. Public health
# can take longer as Cloudflare reconnects; check local release first.
for ((check=1;check<=30;check++)); do
  printf 'Web manager readiness check %s/30\n' "$check" >&2
  [[ "$(timeout 20s systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || stop 'backend PID changed during web readiness'
  if TARGET_SHA="$TARGET" python3 - <<'PYREADY'
import json,os,subprocess,sys,urllib.request
from scripts.release_probe import probe_headers
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],timeout=6))
    url='http://127.0.0.1:5180/__sterling_web_health'
    request=urllib.request.Request(url,headers=probe_headers(url))
    with urllib.request.urlopen(request,timeout=3) as response:
        h=json.load(response)
except (OSError,ValueError,subprocess.SubprocessError):
    sys.exit(1)
sha=os.environ['TARGET_SHA']
if (s.get('manager_source_sha')==sha and
        s.get('release_ref')=='origin/main' and
        s.get('release_auto_fetch') is True and
        h.get('release_commit')==sha):
    sys.exit(0)
sys.exit(1)
PYREADY
  then
    echo 'Reviewed web manager and local publication verified.'
    exit 0
  fi
  sleep 2
done
stop 'reviewed web supervisor did not publish locally; inspect web journal; broker backend unchanged'
