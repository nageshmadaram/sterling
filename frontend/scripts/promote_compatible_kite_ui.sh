#!/usr/bin/env bash
# One-shot frontend compatibility release. Does not change local HEAD,
# backend/.env, systemd, trading control files, the active backend, or tunnels.
# The manager continues following origin/main; that may report a stale target
# after this manual compatible UI promotion until backend deployment is safe.
set -Eeuo pipefail
umask 077

EXPECTED="${1:-}"
BASE="24190b903390839368d332c4ab1f4afb22393ab2"
BACKEND="5c609eb1a99398b7a70246f80c7937c2330eefc3"
MAIN="b28c68b8786eba1ccf8f621ffbaa920df4e89459"
REF="refs/remotes/origin/release/kite-connected-safe-ui-20261108"
MANAGER_SHA256="1df6d4665ef5c89a5742537a9ec171e35168363dba3af017fdf2dc77087e27d3"

[[ "$EXPECTED" =~ ^[a-f0-9]{40}$ ]] || { echo "STOP: exact candidate SHA required"; exit 2; }
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
[[ "$ROOT" == "$HOME/Sterling" ]] || { echo "STOP: incorrect Sterling installation"; exit 2; }
[[ ! -L scripts && -d scripts && ! -L backend/.env ]] || { echo "STOP: untrusted checkout configuration"; exit 2; }
[[ "$(git rev-parse HEAD)" == "$BACKEND" ]] || { echo "STOP: local backend checkout changed"; exit 2; }
[[ "$(git rev-parse origin/main)" == "$MAIN" ]] || { echo "STOP: main release moved"; exit 2; }

# No forced fetch, no checkout, no branch merge, no source or secret edits.
git fetch --no-tags origin \
  refs/heads/release/kite-connected-safe-ui-20261108:"$REF"
[[ "$(git rev-parse "$REF^{commit}")" == "$EXPECTED" ]] || {
  echo "STOP: candidate ref changed"; exit 2;
}
# This candidate is exactly one commit after the last verified UI release.
[[ "$(git rev-parse "$EXPECTED^")" == "$BASE" ]] || {
  echo "STOP: candidate is not a direct child of published UI"; exit 2;
}
git merge-base --is-ancestor "$BASE" "$EXPECTED" || {
  echo "STOP: missing published UI ancestry"; exit 2;
}

# Only approved UI and UI test paths can differ from the published release.
while IFS= read -r path; do
  case "$path" in
    frontend/*) ;;
    *) echo "STOP: non-frontend change in candidate"; exit 2 ;;
  esac
done < <(git diff --name-only --no-renames "$BASE" "$EXPECTED")

# Keep the release equal to reviewed main UI except four deliberate changes:
# the UI-only recovery disables backend-dependent disconnect, its two tests
# match that behavior, and the release-only publisher is not part of main.
python3 - "$EXPECTED" "$MAIN" <<'PY'
import subprocess,sys
candidate,main=sys.argv[1:]
allowed={
 'frontend/src/components/kite/KiteProtectedLogout.tsx',
 'frontend/src/components/kite/KiteSessionGuard.tsx',
 'frontend/src/components/kite/__tests__/KiteSessionGuardCard.test.tsx',
 'frontend/e2e/kite-connected-sheet-compact.spec.ts',
 'frontend/src/hooks/useKite.ts',
 'frontend/scripts/promote_compatible_kite_ui.sh',
}
paths=set(subprocess.check_output(
 ['git','diff','--name-only','--no-renames',candidate,main,'--','frontend'],
 text=True,timeout=12).splitlines())
if not paths.issubset(allowed):
 raise SystemExit('STOP: unreviewed main-to-candidate frontend differences: '+repr(sorted(paths-allowed)))
print('Validated main frontend parity; unsupported backend opt-out withheld.')
PY

# Confirm systemd owns the engine and it is still running, before building.
systemctl --user is-active --quiet sterling-backend.service || {
  echo "STOP: broker systemd service not active"; exit 2;
}
python3 - "$BASE" "$BACKEND" <<'PY'
import json,subprocess,sys
s=json.loads(subprocess.check_output(["./sterling.sh","status"],text=True,timeout=12))
expected_ui,expected_backend=sys.argv[1:]
assert s.get("manager_running") is True and s.get("gateway_running") is True, "presentation unavailable"
assert s.get("backend_ready") is True and s.get("backend_listening") is True, "backend unavailable"
assert s.get("backend_runtime_sha")==expected_backend, "backend identity changed"
assert s.get("local_release_commit")==expected_ui, "published UI is not the reviewed base"
assert s.get("release_ref")=="origin/main", "publisher already redirected"
print("Preflight: broker supervisor preserved; published UI and backend pinned.")
PY

FREE="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 2097152 )) || {
  echo "STOP: insufficient 2 GiB disk reserve; old UI remains"; exit 2;
}

# The loaded publisher is EXACTLY the reviewed implementation in this Git
# object, never whatever scripts/sterling_stack.py exists in the live checkout.
REVIEWED="$(mktemp "$ROOT/scripts/.reviewed-compatible-ui-XXXXXXXX.py")"
trap 'rm -f "$REVIEWED"' EXIT
git show "$EXPECTED:scripts/sterling_stack.py" > "$REVIEWED"
[[ "$(sha256sum "$REVIEWED" | awk '{print $1}')" == "$MANAGER_SHA256" ]] || {
  echo "STOP: reviewed publisher source hash mismatch"; exit 2;
}

# The candidate builds in its OWN staging directory, never the running
# manager's shared committed-source staging directory. Immutable releases and
# atomic published pointer are handled by Sterling's existing publisher.
export STERLING_COMPAT_UI_EXPECTED="$EXPECTED"
export STERLING_COMPAT_UI_REF="$REF"
export STERLING_COMPAT_UI_BACKEND="$BACKEND"
export STERLING_COMPAT_UI_BASE="$BASE"
export STERLING_COMPAT_UI_REVIEWED="$REVIEWED"
python3 - <<'PY'
import importlib.util,json,os,subprocess
from pathlib import Path

expected=os.environ['STERLING_COMPAT_UI_EXPECTED']
backend=os.environ['STERLING_COMPAT_UI_BACKEND']
base=os.environ['STERLING_COMPAT_UI_BASE']
ref=os.environ['STERLING_COMPAT_UI_REF']
source=Path(os.environ['STERLING_COMPAT_UI_REVIEWED'])
spec=importlib.util.spec_from_file_location('reviewed_compatible_ui_publisher',source)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
if m.ROOT != Path.cwd():
    raise SystemExit('STOP: reviewed publisher loaded from wrong checkout')
if m.backend_runtime_sha()!=backend:
    raise SystemExit('STOP: running broker identity changed')
if m.backend_ui_skew(expected,backend)!='backend_older':
    raise SystemExit('STOP: missing or unexpected source ancestry')
if not m.frontend_only_release_compatible(expected,backend):
    raise SystemExit('STOP: backend/client source proof failed')
if not m.frontend_only_release_compatible(base,backend):
    raise SystemExit('STOP: currently published base is not verified')

p=m.CommittedFrontend(ref)
if p.current()!=base:
    raise SystemExit('STOP: public UI changed since preflight')

# This staging area is independent from the presentation manager's background
# npm/build work. We do NOT borrow or modify its node_modules directory.
p.stage=m.STATE/('compatible-stage-'+expected[:16])
p.frontend=p.stage/'frontend'
p.lock_stamp=p.stage/'npm-lock.sha256'

# The unattended origin/main manager cannot promote its incompatible backend
# source against this running SHA. If a new main or backend was detected, fail
# before any UI pointer change.
current_main=subprocess.check_output(['git','rev-parse','origin/main'],text=True).strip()
if current_main!='b28c68b8786eba1ccf8f621ffbaa920df4e89459':
    raise SystemExit('STOP: main moved during release')
if m.frontend_only_release_compatible(current_main,backend):
    raise SystemExit('STOP: main auto-publisher may race this candidate')

m.require_release_headroom()
published,promoted=p.publish()
if published!=expected or m.backend_runtime_sha()!=backend:
    raise SystemExit('STOP: publication identity not verified')
print(json.dumps({'candidate':expected,'published':published,
  'promoted':promoted,'backend_restarted':False,
  'backend_sha':backend,'cloudflare_rotated':False},sort_keys=True))
PY

# Verify actual HTTP delivery, not stale supervisor status or Git history.
python3 - "$EXPECTED" <<'PY'
import json,subprocess,sys,urllib.request
expected=sys.argv[1]
status=json.loads(subprocess.check_output(['./sterling.sh','urls'],text=True,timeout=12))
base=status.get('cloudflare','')
if not base.startswith('https://'):
    raise SystemExit('PUBLISHED LOCALLY; CLOUDFLARE URL UNKNOWN')
for origin in ('http://127.0.0.1:5180',base):
    for path,key in (('/__sterling_web_health','release_commit'),('/sterling-build.json','sha')):
        try:
            req=urllib.request.Request(origin+path,headers={'Cache-Control':'no-cache'})
            with urllib.request.urlopen(req,timeout=12) as response:
                data=json.load(response)
        except Exception:
            raise SystemExit('PUBLISHED LOCALLY; URL RECEIPT UNAVAILABLE: '+path)
        actual=data.get(key)
        print(origin, path, actual)
        if actual!=expected:
            raise SystemExit('PUBLISHED LOCALLY; REMOTE RELEASE NOT VERIFIED')
print('VERIFIED: compatible UI is published on localhost and Cloudflare.')
print('IMPORTANT: main is still newer; resume origin/main only after a controlled backend upgrade.')
PY
