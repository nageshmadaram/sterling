#!/usr/bin/env bash
# Read-only proof after separately approved, backend-compatible presentation publish.
# Usage: bash navigation_ux_verify_published.sh <merged-main-sha> <prepublish-backend-sha> <prepublish-backend-pid>
set -Eeuo pipefail
export GIT_PAGER=cat PAGER=cat SYSTEMD_PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
TARGET="${1:?Pass the exact merged main SHA}"
BEFORE_BACKEND="${2:?Pass the backend SHA captured before publication}"
BEFORE_PID="${3:?Pass the backend service MainPID captured before publication}"
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
for sha in "$TARGET" "$BEFORE_BACKEND"; do
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || fail "SHA argument is invalid"
done
[[ "$BEFORE_PID" =~ ^[1-9][0-9]*$ ]] || fail "Backend PID is invalid"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
[[ "$(git rev-parse refs/remotes/origin/main)" == "$TARGET" ]] ||
  fail "Remote main is not the reviewed target"
[[ "$(git rev-parse HEAD)" == "$TARGET" ]] ||
  fail "Installed checkout is not the reviewed main"
RUNNING_PID="$(systemctl --user show sterling-backend.service -p MainPID --value 2>/dev/null)" ||
  fail "Cannot read backend process identity"
[[ "$RUNNING_PID" == "$BEFORE_PID" ]] ||
  fail "Backend PID changed during UI publication"
CURRENT_BACKEND="$(curl -fsS --max-time 8 http://127.0.0.1:8000/api/v1/health/live |
  python3 -c 'import json,sys;print(json.load(sys.stdin).get("backend_sha",""))')" ||
  fail "Cannot read live backend source identity"
[[ "$CURRENT_BACKEND" == "$BEFORE_BACKEND" ]] ||
  fail "Backend executable SHA changed during UI publication"

# The TV HTML is private and served by the backend, not the public frontend
# bundle. A matching Cloudflare frontend SHA alone does not prove this file.
TEMPLATE=backend/app/media_templates/tv.html
[[ -f "$TEMPLATE" && ! -L "$TEMPLATE" ]] ||
  fail "Protected media template unavailable or symlinked"
EXPECTED_BLOB="$(git rev-parse --verify "$TARGET:$TEMPLATE")" ||
  fail "Reviewed release lacks protected TV HTML"
INSTALLED_BLOB="$(git hash-object -- "$TEMPLATE")" ||
  fail "Cannot hash installed protected TV HTML"
[[ "$INSTALLED_BLOB" == "$EXPECTED_BLOB" ]] ||
  fail "Running checkout TV document is not the reviewed release template"

STATUS="$(./sterling.sh status)" || fail "Sterling status probe failed"
STATUS="$STATUS" TARGET="$TARGET" BACKEND="$BEFORE_BACKEND" python3 - <<'PY'
import json,os,sys
try: status=json.loads(os.environ["STATUS"])
except (ValueError,TypeError): raise SystemExit("BLOCKED: invalid status JSON")
sha=os.environ["TARGET"]
for field in ("release_commit","local_release_commit","dev_release_commit","cloudflare_release_commit"):
    value=status.get(field)
    print(f"{field}: {value}")
    if value != sha:
        raise SystemExit(f"BLOCKED: {field} does not match the reviewed release")
for field in ("manager_running","gateway_running","backend_process_verified"):
    value=status.get(field)
    print(f"{field}: {value}")
    if value is not True:
        raise SystemExit(f"BLOCKED: {field} is not verified")
if status.get("backend_runtime_sha") != os.environ["BACKEND"]:
    raise SystemExit("BLOCKED: runtime backend SHA changed")
print("PASS: RELEASE_IDENTITY_AND_BACKEND_FLATNESS_UNCHANGED_BY_UI_PUBLISH")
PY
echo "PASS: PROTECTED_TV_TEMPLATE_SHA=$EXPECTED_BLOB"
echo "PASS: PUBLISHED_COMMIT=$TARGET"
