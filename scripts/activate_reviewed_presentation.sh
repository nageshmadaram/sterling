#!/usr/bin/env bash
# Activate a SHA-pinned, reviewed presentation manager against origin/main.
# Web-only service restart; never touch trading service, orders, databases or tunnels directly.
set -Eeuo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
ROOT="$PWD"
TARGET="${1:?usage: activate_reviewed_presentation.sh <reviewed target SHA>}"
stop() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] || stop 'invalid commit identity'
[[ "$(git rev-parse origin/main)" == "$TARGET" ]] || stop 'origin/main advanced during release'
[[ -f backend/.env && ! -L backend/.env ]] || stop 'backend/.env not a regular file'
[[ -d scripts && ! -L scripts ]] || stop 'scripts directory not trusted'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || stop 'trading backend service inactive'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || stop 'web supervisor service inactive'
# Check both current service executable and named tunnel contract before altering anything.
[[ "$(systemctl --user show sterling-web.service -p MainPID --value)" =~ ^[1-9][0-9]*$ ]] || stop 'missing web service process ID'
BACKEND_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ ]] || stop 'missing backend supervisor process ID'
current_command="$(systemctl --user show sterling-web.service -p ExecStart --value)"
[[ "$current_command" == *"$ROOT/scripts/"* && "$current_command" == *' run '* ]] || stop 'unrecognized web manager ExecStart; cannot safely replace'

read_status() { ./sterling.sh status; }
status="$(read_status)" || stop 'unable to inspect current presentation state'
CURRENT_STATUS="$status" ROOT="$ROOT" python3 - <<'PY' || stop 'named tunnel or web-manager ownership preflight failed'
import json, os, pathlib, sys
from urllib.parse import urlsplit
s=json.loads(os.environ['CURRENT_STATUS'])
if s.get('phase') not in {'ready','degraded'} or not s.get('manager_running') or not s.get('gateway_running'):
    sys.exit(1)
if s.get('manager_script_kind') not in {'pinned','canonical'}:
    sys.exit(1)
if s.get('mode') != 'named' or not s.get('cloudflare_url'):
    sys.exit(1)
name=urlsplit(s['cloudflare_url']).hostname
if not name or name != 'www.sterlinghq.me':
    sys.exit(1)
values={}
for line in (pathlib.Path(os.environ['ROOT'])/'backend/.env').read_text().splitlines():
    key,sep,value=line.partition('=')
    if sep: values[key.strip()]=value.strip().strip('"\'')
configured=values.get('STERLING_CLOUDFLARE_HOSTNAME','')
if urlsplit(configured).hostname != name:
    sys.exit(1)  # Named site must remain configured across service restarts.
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

# The helper updates ONLY the two presentation enrollment variables in the
# existing .env via a restricted atomic rewrite; it does not touch credentials.
bash scripts/enable_remote_ui_updates.sh >/dev/null

DROPIN_DIR="$HOME/.config/systemd/user/sterling-web.service.d"
# Reuse the higher-priority managed slot used by the legacy media publisher.
DROPIN="$DROPIN_DIR/zzzzzzzz-compatible-media-ui.conf"
mkdir -p "$DROPIN_DIR"
[[ ! -L "$DROPIN_DIR" && ! -L "$DROPIN" ]] || stop 'unsafe web drop-in location'
if [[ -e "$DROPIN" ]]; then
  [[ -f "$DROPIN" ]] || stop 'existing drop-in is not a regular file'
  python3 - "$DROPIN" "$ROOT" <<'PYDROP' || stop 'existing drop-in is not an exact Sterling-managed entrypoint'
import pathlib, re, shlex, sys
p, root = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).resolve()
lines = p.read_text().splitlines()
assert len(lines) == 4
assert lines[0] in {"# Sterling approved media presentation release", "# Sterling managed reviewed presentation release"}
assert lines[1:3] == ["[Service]", "ExecStart="]
assert lines[3].startswith("ExecStart=")
argv = shlex.split(lines[3].split("=", 1)[1])
assert len(argv) == 4 and argv[2:] == ["run", "--skip-build"]
assert pathlib.Path(argv[0]).resolve() == (root / "backend/.venv/bin/python").resolve()
manager = pathlib.Path(argv[1])
assert manager.parent.resolve() == root / "scripts"
assert re.fullmatch(r"\.sterling-web-[a-f0-9]{40}\.py", manager.name)
PYDROP
fi
# Roll back only our web-only systemd override on activation failure. The
# original service entrypoint remains untouched; never alter the backend unit.
HAD_DROPIN=0
BACKUP_DROP=''
if [[ -f "$DROPIN" ]]; then
  HAD_DROPIN=1
  BACKUP_DROP="$(mktemp "$DROPIN_DIR/.previous-reviewed-web-XXXXXXXX.conf")"
  cp -p -- "$DROPIN" "$BACKUP_DROP"
fi
DROPIN_ACTIVATED=0
WEB_RESTART_ATTEMPTED=0
cleanup_activation() {
  result=$?
  trap - EXIT
  if (( result != 0 && DROPIN_ACTIVATED == 1 )); then
    echo 'Web-only manager activation failed; restoring previous web service entrypoint.' >&2
    if (( HAD_DROPIN == 1 )); then
      cp -p -- "$BACKUP_DROP" "$DROPIN"
    else
      rm -f -- "$DROPIN"
    fi
    systemctl --user daemon-reload || true
    if (( WEB_RESTART_ATTEMPTED == 1 )); then
      systemctl --user restart sterling-web.service || true
    fi
  fi
  if [[ -n "${TMP_DROP:-}" ]]; then rm -f -- "$TMP_DROP"; fi
  if [[ -n "$BACKUP_DROP" ]]; then rm -f -- "$BACKUP_DROP"; fi
  exit "$result"
}
trap cleanup_activation EXIT
TMP_DROP="$(mktemp "$DROPIN_DIR/.reviewed-web-XXXXXXXX.conf")"
{
  echo '# Sterling managed reviewed presentation release'
  echo '[Service]'
  echo 'ExecStart='
  printf 'ExecStart=%s/backend/.venv/bin/python %s run --skip-build\n' "$ROOT" "$PIN"
} > "$TMP_DROP"
chmod 600 "$TMP_DROP"
mv -f "$TMP_DROP" "$DROPIN"
DROPIN_ACTIVATED=1
systemctl --user daemon-reload
loaded_command="$(systemctl --user show sterling-web.service -p ExecStart --value)"
if [[ "$loaded_command" != *"$PIN run --skip-build"* ]]; then
  systemctl --user show sterling-web.service -p FragmentPath -p DropInPaths
  stop 'reviewed web service override was not loaded; inspect precedence, backend unchanged'
fi

printf 'Activating reviewed web manager %s (trading backend unchanged)\n' "${TARGET:0:12}"
WEB_RESTART_ATTEMPTED=1
systemctl --user restart sterling-web.service || stop 'web-only restart failed; inspect journalctl --user -u sterling-web.service'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BACKEND_PID" ]] || stop 'backend supervisor PID changed unexpectedly; verify broker health'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || stop 'backend service no longer active'

# The new supervisor must have loaded the reviewed manager and origin/main
# enrollment before the caller attempts any one-shot promotion. Public health
# can take longer as Cloudflare reconnects; check local release first.
for ((check=1;check<=30;check++)); do
  if TARGET_SHA="$TARGET" python3 - <<'PYREADY'
import json,os,subprocess,sys,urllib.request
try:
    s=json.loads(subprocess.check_output(['./sterling.sh','status'],timeout=6))
    with urllib.request.urlopen('http://127.0.0.1:5180/__sterling_web_health',timeout=3) as response:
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
