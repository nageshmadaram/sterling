#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd "$HOME/Sterling"
ROOT="$PWD"
TARGET=cda0ee8da2b768a7874e4a0a8f7caa7d27146c72
PUBLIC=ca2098cd95601a402bebb12292644f029884dd80
BASE=56e9300fa23a6b33861dcb99431a8c5e3cf7f077
fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
free_bytes() { df -PB1 "$1" | awk 'NR==2{print $4}'; }
reserve() { (( $(free_bytes "$ROOT") >= 2147483648 )) || fail 'Under 2 GiB free on root'; }
sha_of() { git rev-parse --verify "$1^{commit}"; }
FREEZE_PHASE=''
recover_interrupted_freeze() {
  local exit_code=$?
  if (( exit_code != 0 )) && [[ -n "$FREEZE_PHASE" ]]; then
    echo "WARNING: interrupted $FREEZE_PHASE; preserving staged and historical artifacts" >&2
    if [[ "$FREEZE_PHASE" == old ]]; then
      if [[ -f "$HISTORY/old-release-original.json" ]]; then
        [[ ! -e "$FROZEN" ]] || mv -- "$FROZEN" "$HISTORY/interrupted-new-release.json"
        mv -- "$HISTORY/old-release-original.json" "$FROZEN"
      fi
      if [[ -d "$HISTORY/old-strategies-original" ]]; then
        [[ ! -e "$LANES" ]] || mv -- "$LANES" "$HISTORY/interrupted-new-strategies"
        mv -- "$HISTORY/old-strategies-original" "$LANES"
      fi
    elif [[ "$FREEZE_PHASE" == new ]]; then
      if [[ -f "$HISTORY/rollback-release-original.json" ]]; then
        [[ ! -e "$FROZEN" ]] || mv -- "$FROZEN" "$HISTORY/interrupted-post-release.json"
        mv -- "$HISTORY/rollback-release-original.json" "$FROZEN"
      fi
      if [[ -d "$HISTORY/rollback-strategies-original" ]]; then
        [[ ! -e "$LANES" ]] || mv -- "$LANES" "$HISTORY/interrupted-post-strategies"
        mv -- "$HISTORY/rollback-strategies-original" "$LANES"
      fi
    fi
  fi
  exit "$exit_code"
}
trap recover_interrupted_freeze EXIT

printf '== 1/8: Pin candidate and existing runtime ==\n'
[[ "$(git branch --show-current)" == main ]] || fail 'Local checkout is not main'
git diff --quiet HEAD -- && git diff --cached --quiet || fail 'Tracked changes present'
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
[[ "$(sha_of origin/main)" == "$TARGET" ]] || fail 'Remote main moved; candidate needs new verification'
[[ "$(sha_of HEAD)" == "$BASE" ]] || fail 'Local HEAD changed; inspect before freezing'
git merge-base --is-ancestor "$BASE" "$TARGET" || fail 'Remote main is not a fast-forward of running source'
[[ -z "$(git diff --name-only "$PUBLIC" "$TARGET" -- frontend/src sterling-iptv sterling-radio backend/app/media_templates)" ]] || fail 'New candidate differs from approved TV/Radio frontend'
systemctl --user is-active --quiet sterling-backend.service || fail 'Trading backend inactive'
systemctl --user is-active --quiet sterling-web.service || fail 'Presentation manager inactive'
BEFORE_PID="$(systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$BEFORE_PID" =~ ^[1-9][0-9]*$ ]] || fail 'Unknown backend PID'
RUNNING="$(curl -fsS --max-time 10 http://127.0.0.1:8000/api/v1/health/live | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["backend_sha"] if d.get("alive") is True else "")')" || fail 'Backend health unavailable'
[[ "$RUNNING" == "$BASE" ]] || fail "Backend identity changed: $RUNNING"
reserve

printf '== 2/8: Verify original failed backup and storage capacity ==\n'
FAILED_LOG=.runtime/maintenance-evidence/mfa-integrated-S2dMfvaF/backup.log
[[ -f "$FAILED_LOG" && ! -L "$FAILED_LOG" ]] || fail 'Original backup evidence missing'
OLD_BACKUP="$(sed -nE 's/^backup[[:space:]]+//p' "$FAILED_LOG" | head -1)"
[[ -n "$OLD_BACKUP" && -d "$OLD_BACKUP" && ! -L "$OLD_BACKUP" && -f "$OLD_BACKUP/manifest.json" ]] || fail 'Original failed backup not verifiable'
BACKUP_ROOT="$(dirname "$OLD_BACKUP")"
[[ -d "$BACKUP_ROOT" && ! -L "$BACKUP_ROOT" ]] || fail 'Backup directory unsafe'
# An operator may select a trusted, mounted ext4/XFS/Btrfs backup volume.
# Never write to an unmounted directory on root by mistake.
if [[ -n "${STERLING_MAINTENANCE_BACKUP_ROOT:-}" ]]; then
  SELECTED="$STERLING_MAINTENANCE_BACKUP_ROOT"
  [[ "$SELECTED" == /* && -d "$SELECTED" && ! -L "$SELECTED" ]] || fail 'Selected backup directory must be an existing absolute non-symlink directory'
  FSTYPE="$(findmnt -no FSTYPE --target "$SELECTED")"
  [[ "$FSTYPE" =~ ^(ext4|btrfs|xfs)$ ]] || fail 'Selected backup drive must be ext4, btrfs or xfs'
  [[ "$(stat -c %d "$SELECTED")" != "$(stat -c %d "$ROOT")" ]] || fail 'Selected backup directory is not a separate mounted filesystem'
  BACKUP_ROOT="$SELECTED"
fi
OLD_SIZE="$(du -sb -- "$OLD_BACKUP" | cut -f1)"
[[ "$OLD_SIZE" =~ ^[0-9]+$ ]] || fail 'Cannot size previous backup'
# Two fresh backups plus one temporary restore (with 2 GiB reserve).
NEEDED=$((3*OLD_SIZE+2147483648))
FREE_BACKUP="$(free_bytes "$BACKUP_ROOT")"
FREE_ROOT="$(free_bytes "$ROOT")"
printf 'Prior backup bytes: %s; root available: %s; backup volume available: %s\n' "$OLD_SIZE" "$FREE_ROOT" "$FREE_BACKUP"
(( FREE_BACKUP > NEEDED )) || fail 'Insufficient backup-volume capacity; set STERLING_MAINTENANCE_BACKUP_ROOT to an existing mounted ext4/btrfs/xfs directory'
if [[ "$(stat -c %d "$ROOT")" == "$(stat -c %d "$BACKUP_ROOT")" ]]; then
  (( FREE_ROOT > NEEDED )) || fail 'Insufficient root space for verified release lifecycle'
fi

printf '== 3/8: Check local tree and running credentials without displaying them ==\n'
# A generated web-manager module is not tracked source. Ignore only if byte-identical
# to its immutable Git object, so freeze cannot silently disregard a source change.
EXCLUDE="$(git rev-parse --git-path info/exclude)"
[[ -f "$EXCLUDE" && ! -L "$EXCLUDE" ]] || fail 'Git exclusion metadata unavailable'
while IFS= read -r -d '' path; do
  if [[ "$path" =~ ^scripts/\.sterling-web-([a-f0-9]{40})\.py$ ]]; then
    PIN_SHA="${BASH_REMATCH[1]}"
    [[ "$(git hash-object -- "$path")" == "$(git rev-parse "$PIN_SHA:scripts/sterling_stack.py" 2>/dev/null)" ]] || fail "Generated manager contents unverified: $path"
    grep -Fxq "/$path" "$EXCLUDE" || printf '/%s\n' "$path" >> "$EXCLUDE"
  else
    fail "Untracked file needs review: $path"
  fi
done < <(git ls-files --others --exclude-standard -z)
[[ -z "$(git status --porcelain)" ]] || fail 'Repository is not clean for immutable freeze'
export STERLING_ROOT="$ROOT"
PY="$ROOT/backend/.venv/bin/python"
[[ -x "$PY" ]] || fail 'Backend Python unavailable'
STATE_ROOT="$(PYTHONPATH="$ROOT/backend" "$PY" - <<'PY'
from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_root
load_sterling_env()
print(state_root().expanduser().resolve())
PY
)"
[[ -d "$STATE_ROOT" && ! -L "$STATE_ROOT" ]] || fail 'State root unavailable'
# Do not prove restore against a different database/state tree than the backend.
PYTHONPATH="$ROOT/backend" "$PY" - "$BEFORE_PID" <<'PY_CONFIG'
import os,sys
from app.core.runtime_env import load_sterling_env
load_sterling_env()
raw=open('/proc/'+sys.argv[1]+'/environ','rb').read().split(b'\0')
live={k.decode(errors='replace'):v.decode(errors='replace') for item in raw if b'=' in item for k,v in [item.split(b'=',1)]}
for key in ('STERLING_STATE_ROOT','STERLING_DB_PATH','STERLING_SAFE_MODE_FILE','STERLING_INTENT_DB','STERLING_OBSERVATIONS_DB_PATH'):
    if live.get(key) and os.environ.get(key) and live[key] != os.environ[key]:
        raise SystemExit('BLOCKED: backup CLI and running backend disagree on '+key)
print('Production-vs-CLI explicitly configured state paths: no mismatch detected')
PY_CONFIG
FROZEN="$STATE_ROOT/data/manifests/release.json"
LANES="$STATE_ROOT/data/manifests/strategies"
[[ -f "$FROZEN" && -d "$LANES" && ! -L "$FROZEN" && ! -L "$LANES" ]] || fail 'Historical frozen manifest or lane directory missing'
[[ -z "$(find "$LANES" -type l -print -quit)" ]] || fail 'Historical frozen lane manifests contain links'

# Freeze changes release metadata. Prove live new-order suppression *first*.
PYTHONPATH="$ROOT/backend" "$PY" - <<'PY_HALT'
import os
from pathlib import Path
from app.core.runtime_env import load_sterling_env
load_sterling_env()
root=Path(os.environ['STERLING_ROOT'])
declared=bool(os.environ.get('STERLING_STATE_ROOT'))
state=Path(os.environ.get('STERLING_STATE_ROOT') or root)
os.environ.setdefault('STERLING_STATE_ROOT',str(state))
os.environ.setdefault('STERLING_DB_PATH',str((state/'data' if declared else root/'backend')/'sterling_paper.db'))
os.environ.setdefault('STERLING_SAFE_MODE_FILE',str(state/'data'/'safe_mode.json'))
from app.services import db
from app.services.live_runtime import _safe_mode_service
if not db.init(): raise SystemExit('BLOCKED: canonical database unavailable')
control=db.get_execution_control(uid='default',account_id='default')
safe=_safe_mode_service().read()
if safe.active is not True or control.get('operator_state')!='HALTED' or control.get('initialized')!=1:
    raise SystemExit('BLOCKED: SAFE_MODE and initialized durable HALT required before freeze')
print('SAFE_MODE + durable global HALT: VERIFIED')
PY_HALT

printf '== 4/8: Archive old release evidence and freeze exact running SHA ==\n'
EVIDENCE="$(mktemp -d "$ROOT/.runtime/maintenance-evidence/fix-restore-XXXXXXXX")"
chmod 700 "$EVIDENCE"
HISTORY="$EVIDENCE/historical-frozen"
mkdir -m 700 "$HISTORY"
cp -p -- "$FROZEN" "$HISTORY/release.json"
cp -a -- "$LANES" "$HISTORY/strategies"
(cd "$HISTORY" && find release.json strategies -type f -print0 | sort -z | xargs -0 sha256sum > ORIGINAL.sha256 && sha256sum -c ORIGINAL.sha256 --quiet)
OLD_ID="$(python3 - "$HISTORY/release.json" <<'PY'
import json,sys
b=json.load(open(sys.argv[1]))['build']
print(str(b.get('runtime_sha','UNKNOWN'))+' / '+str(b.get('release_tag','UNKNOWN')))
PY
)"
printf 'Historical frozen build: %s\nArchive: %s\n' "$OLD_ID" "$HISTORY"
TAG="sterling-rollback-before-mfa-20261112-${BASE:0:12}"
if git rev-parse --verify "refs/tags/$TAG^{}" >/dev/null 2>&1; then
  [[ "$(git rev-parse "refs/tags/$TAG^{}")" == "$BASE" ]] || fail 'Rollback tag collides with another SHA'
else
  git tag -a "$TAG" "$BASE" -m "Existing running backend rollback identity $BASE"
fi
export STERLING_RELEASE_TAG="$TAG"
export STERLING_BACKUP_ROOT="$BACKUP_ROOT"
mkdir -p "$BACKUP_ROOT/.sterling-maintenance-tmp"
[[ ! -L "$BACKUP_ROOT/.sterling-maintenance-tmp" ]] || fail 'Unsafe restore scratch path'
chmod 700 "$BACKUP_ROOT/.sterling-maintenance-tmp"
export TMPDIR="$BACKUP_ROOT/.sterling-maintenance-tmp"
# The original frozen pair is retained under historical-frozen, never overwritten.
FREEZE_PHASE=old
mv -- "$FROZEN" "$HISTORY/old-release-original.json"
mv -- "$LANES" "$HISTORY/old-strategies-original"
./scripts/sterlingctl freeze > "$EVIDENCE/freeze-pre.log" 2>&1 || fail "Rollback freeze failed; originals retained at $HISTORY"
./scripts/sterlingctl verify > "$EVIDENCE/verify-pre.log" 2>&1 || fail 'Rollback frozen lane verification failed'
FREEZE_PHASE=''

printf '== 5/8: Produce and restore new backup, then verify broker maintenance ==\n'
reserve
./scripts/sterlingctl backup > "$EVIDENCE/backup-pre.log" 2>&1 || fail 'New backup failed'
BACKUP="$(sed -nE 's/^backup[[:space:]]+//p' "$EVIDENCE/backup-pre.log" | head -1)"
[[ -n "$BACKUP" && -f "$BACKUP/manifest.json" && ! -L "$BACKUP" ]] || fail 'New backup is not authentic'
./scripts/sterlingctl restore-check > "$EVIDENCE/restore-pre.log" 2>&1 || {
  tail -18 "$EVIDENCE/restore-pre.log"
  fail 'New backup did not restore; backend preserved'
}
RESTORE_DIR="$(mktemp -d "$BACKUP_ROOT/.sterling-maintenance-tmp/maintenance-XXXXXXXX")"
chmod 700 "$RESTORE_DIR"
./scripts/sterlingctl maintenance-check "$BACKUP" "$RESTORE_DIR" > "$EVIDENCE/maintenance.json" 2>&1 || {
  cat "$EVIDENCE/maintenance.json"
  fail 'Maintenance gate failed: no backend restart'
}
python3 - "$EVIDENCE/maintenance.json" "$RUNNING" <<'PY'
import json,sys
p=json.load(open(sys.argv[1]));sha=sys.argv[2]
assert p.get('maintenance_restart_allowed') is True
assert p.get('restore_passed') is True
assert p.get('running_sha') == p.get('backup_sha') == sha
assert p.get('safe_mode_active') is True
assert p.get('operator_state') == 'HALTED'
assert p.get('authorizes_new_entries') is False
print('BACKUP/RESTORE + BROKER MAINTENANCE: PASS')
PY
# Remove only the temporary isolated restore copy (not source or backup evidence).
[[ "$RESTORE_DIR" == "$BACKUP_ROOT"/.sterling-maintenance-tmp/maintenance-* && -d "$RESTORE_DIR" && ! -L "$RESTORE_DIR" ]] || fail 'Unexpected restore path'
rm -rf --one-file-system -- "$RESTORE_DIR"
reserve

printf '== 6/8: Controlled backend fast-forward and restart ==\n'
[[ "$(sha_of origin/main)" == "$TARGET" ]] || fail 'Remote changed; do not deploy stale candidate'
[[ "$(sha_of HEAD)" == "$BASE" ]] || fail 'Checkout changed during backup'
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$BEFORE_PID" ]] || fail 'Backend process changed'
[[ "$(curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live | python3 -c 'import sys,json;print(json.load(sys.stdin).get("backend_sha", ""))')" == "$BASE" ]] || fail 'Running SHA changed'
git merge --ff-only "$TARGET"
[[ "$(sha_of HEAD)" == "$TARGET" ]] || fail 'Source did not fast-forward to approved target'
mkdir -p backend/logs
[[ ! -L backend/logs ]] || fail 'Unsafe backend log directory'
printf 'MFA maintenance %s; rollback exact source %s; proof %s\n' "$TARGET" "$BASE" "$EVIDENCE" > backend/logs/restart-reason
systemctl --user restart sterling-backend.service || fail 'Backend restart failed; rollback source and historical evidence retained'
READY=0
for i in $(seq 1 45); do
  ACTUAL="$(curl -fsS --max-time 4 http://127.0.0.1:8000/api/v1/health/live 2>/dev/null | python3 -c 'import json,sys;x=json.load(sys.stdin);print(x.get("backend_sha","") if x.get("alive") is True else "")' 2>/dev/null || true)"
  if [[ "$ACTUAL" == "$TARGET" ]]; then READY=1;break;fi
  sleep 2
done
[[ "$READY" == 1 ]] || fail 'New backend health identity not verified; do not enable entries'

printf '== 7/8: Freeze new runtime under distinct release tag and prove restoration ==\n'
POST_TAG="sterling-mfa-maintenance-20261112-${TARGET:0:12}"
[[ ! -e "$FROZEN" || ! -L "$FROZEN" ]] || fail 'New frozen manifest is unsafe'
[[ -f "$FROZEN" ]] || fail 'Rollback frozen manifest missing after restart'
cp -p -- "$FROZEN" "$HISTORY/rollback-release.json"
cp -a -- "$LANES" "$HISTORY/rollback-strategies"
if git rev-parse --verify "refs/tags/$POST_TAG^{}" >/dev/null 2>&1; then
  [[ "$(git rev-parse "refs/tags/$POST_TAG^{}")" == "$TARGET" ]] || fail 'New release tag collision'
else
  git tag -a "$POST_TAG" "$TARGET" -m "MFA backend maintenance release $TARGET"
fi
export STERLING_RELEASE_TAG="$POST_TAG"
[[ -z "$(git status --porcelain)" ]] || fail 'Post-restart source not clean; abort new freeze'
FREEZE_PHASE=new
mv -- "$FROZEN" "$HISTORY/rollback-release-original.json"
mv -- "$LANES" "$HISTORY/rollback-strategies-original"
./scripts/sterlingctl freeze > "$EVIDENCE/freeze-post.log" 2>&1 || fail 'New release freeze failed; rollback record retained'
./scripts/sterlingctl verify > "$EVIDENCE/verify-post.log" 2>&1 || fail 'New frozen release did not verify'
FREEZE_PHASE=''
reserve
./scripts/sterlingctl backup > "$EVIDENCE/backup-post.log" 2>&1 || fail 'Post-release backup failed'
BACKUP_POST="$(sed -nE 's/^backup[[:space:]]+//p' "$EVIDENCE/backup-post.log" | head -1)"
[[ -n "$BACKUP_POST" && "$BACKUP_POST" != "$BACKUP" && -f "$BACKUP_POST/manifest.json" && ! -L "$BACKUP_POST" ]] || fail 'Post-release backup identity unavailable'
./scripts/sterlingctl restore-check > "$EVIDENCE/restore-post.log" 2>&1 || { tail -18 "$EVIDENCE/restore-post.log";fail 'Post-release restore failed'; }
PYTHONPATH="$ROOT/backend" "$PY" - "$BACKUP_POST" "$TARGET" <<'PY_VERIFY'
from app.core.backup_manifest import prove_restore, read_backup_manifest
from pathlib import Path
import sys
p=Path(sys.argv[1]); sha=sys.argv[2]
m=read_backup_manifest(p/'manifest.json')
assert m.release_sha == sha
proof=prove_restore(p)
assert proof.passed is True and not proof.failures, 'post-release backup exact-path restore failed'
print('EXACT POST-RELEASE RESTORE: PASS')
PY_VERIFY
reserve

printf '== 8/8: Publish compatible UI and verify public exact identity ==\n'
bash scripts/deploy_presentation.sh || fail 'UI publication failed; do not switch broker live entries on'
python3 - "$TARGET" <<'PY'
import json,sys,urllib.request
from scripts.release_probe import probe_headers
expected=sys.argv[1]
for url,key in [('http://127.0.0.1:8000/api/v1/health/live','backend_sha'),('http://127.0.0.1:5180/sterling-build.json','sha'),('https://www.sterlinghq.me/sterling-build.json','sha')]:
    request=urllib.request.Request(url,headers=probe_headers(url))
    with urllib.request.urlopen(request,timeout=12) as r: j=json.load(r)
    if j.get(key)!=expected:raise SystemExit('RELEASE IDENTITY MISMATCH: '+url)
    print('VERIFIED',url,j[key][:12])
print('DEPLOYED: compatible backend/frontend; NO LIVE TRADING AUTHORIZATION')
PY
printf 'EVIDENCE=%s\n' "$EVIDENCE"
