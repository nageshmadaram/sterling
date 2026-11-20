#!/usr/bin/env bash
# One-shot frontend-only, no-OAuth Sterling navigation release.
# Run from the existing Ubuntu checkout. Never restart backend or change trades.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "$(git rev-parse --show-toplevel)"
fail() { echo "BLOCKED: $*" >&2; exit 2; }
TARGET="$1"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || fail 'invalid release SHA'
REF=refs/remotes/origin/release/navigation-no-oauth-20261120
REVIEWED_RUNNER=d15e8fab5244da7848d999e59f067474531f9e0a
EXPECTED_BACKEND=da35478086d324173b2033c01e79681c234f8845
git fetch --no-tags origin refs/heads/release/navigation-no-oauth-20261120:"$REF"
[[ "$(git rev-parse "$REF")" == "$TARGET" ]] || fail 'release branch advanced after pinning'
git fetch --no-tags origin refs/heads/fix/mobile-utility-navigation-shell-20261120:refs/remotes/origin/fix/mobile-utility-navigation-shell-20261120
[[ "$(systemctl --user is-active sterling-backend.service)" == active ]] || fail 'backend service unavailable'
[[ "$(systemctl --user is-active sterling-web.service)" == active ]] || fail 'web supervisor unavailable'
[[ -L .runtime/stack/published ]] || fail 'no existing published release'
PREVIOUS="$(basename "$(readlink -f .runtime/stack/published)")"
[[ "$PREVIOUS" =~ ^[a-f0-9]{40}$ ]] || fail 'published release identity unknown'
git merge-base --is-ancestor "$PREVIOUS" "$TARGET" || fail 'candidate would rewind/diverge from the active public release'
BACKEND="$(python3 - <<'PY'
import json,urllib.request
with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=6) as response:
    print(json.load(response).get('backend_sha',''))
PY
)" || fail 'backend identity probe failed'
[[ "$BACKEND" == "$EXPECTED_BACKEND" ]] || fail 'running backend is not the previously verified compatibility baseline'
FREE="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 2097152 )) || fail 'less than 2 GiB free'
echo "Source-only acceptance for immutable $TARGET"
git show "$REVIEWED_RUNNER:scripts/verify_mobile_utility_navigation.sh" | bash -s -- "$TARGET" || fail 'source acceptance failed; nothing published'
STAGE="$(mktemp "$PWD/scripts/.navigation-stage-XXXXXXXX.py")"
MANAGER="$(mktemp "$PWD/scripts/.navigation-manager-XXXXXXXX.py")"
trap 'rm -f -- "$STAGE" "$MANAGER"' EXIT
git show "$TARGET:scripts/stage_immutable_ui.py" > "$STAGE"
git show "$TARGET:scripts/sterling_stack.py" > "$MANAGER"
[[ -s "$STAGE" && -s "$MANAGER" ]] || fail 'pinned operator source unavailable'
echo "Staging immutable frontend separately from the running web manager"
python3 "$STAGE" "$TARGET" "$REF" || fail 'immutable frontend staging failed'
echo 'Applying publisher source/contract gates and atomic UI promotion'
python3 - "$MANAGER" "$TARGET" "$REF" "$BACKEND" <<'PY'
import importlib.util,json,subprocess,sys,time
from urllib.parse import urlsplit
manager_path,target,ref,backend=sys.argv[1:]
spec=importlib.util.spec_from_file_location('sterling_navigation_publisher',manager_path)
if spec is None or spec.loader is None:
    raise SystemExit('BLOCKED: publisher could not be loaded')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
publisher=m.CommittedFrontend(ref)
if publisher.resolve_commit()!=target or m.backend_runtime_sha()!=backend:
    raise SystemExit('BLOCKED: release reference or backend identity changed')
previous=publisher.current()
if not previous:
    raise SystemExit('BLOCKED: no trusted active release')
check=subprocess.run(['git','merge-base','--is-ancestor',previous,target],check=False)
if check.returncode!=0:
    raise SystemExit('BLOCKED: release would rewind current public UI')
state=m.read_state()
public=(state.get('urls') or {}).get('cloudflare') or state.get('cloudflare_url','')
if urlsplit(public).scheme!='https' or urlsplit(public).hostname!='www.sterlinghq.me':
    raise SystemExit('BLOCKED: expected named Cloudflare origin not verified')
def pid():
    return subprocess.check_output(
        ['systemctl','--user','show','sterling-backend.service','-p','MainPID','--value'],
        text=True,timeout=6).strip()
original_pid=pid()
sha,promoted=publisher.publish()
# Let the existing automatic presentation publisher complete a polling cycle;
# a stale manager must not silently replace this exact candidate.
time.sleep(16)
local=m._served_frontend_revision('http://127.0.0.1:5180',timeout=7)
remote=m._served_frontend_revision(public,timeout=10)
actual=publisher.current()
backend_unchanged=(m.backend_runtime_sha()==backend and pid()==original_pid)
result={'target_sha':target,'published_sha':actual,'promoted':promoted,
        'local_sha':local or None,'cloudflare_sha':remote or None,
        'backend_unchanged':backend_unchanged,
        'source_acceptance':'passed_before_promotion'}
print(json.dumps(result,indent=2))
if not (sha==target and actual==target and local==target and remote==target and backend_unchanged):
    raise SystemExit('PUBLICATION NOT VERIFIED: inspect release status; do not change broker safety gates')
print('DEPLOYED_AND_PUBLICLY_VERIFIED='+target)
PY
