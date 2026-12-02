#!/usr/bin/env bash
# One-command, backend-restart-free presentation deployment.
# The immutable publisher still enforces backend source, API, gateway and asset
# compatibility. This wrapper only permits the two backend-served media HTML
# templates to advance on disk; it never edits execution or protection state.
set -Eeuo pipefail
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
umask 077
source "$ROOT/scripts/web_release_lock.sh"
sterling_web_release_lock
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0

abort() { echo "BLOCKED: $*" >&2; exit 2; }
[[ "$(git branch --show-current)" == main ]] || abort 'Run on the local main branch'
git diff --quiet HEAD -- || abort 'Tracked working-tree edits present; preserving them'
git diff --cached --quiet || abort 'Staged changes present; preserving them'
[[ "$(timeout 20s systemctl --user show sterling-backend.service -p ActiveState --value 2>/dev/null)" == active ]] || abort 'Backend service inactive'
[[ "$(timeout 20s systemctl --user show sterling-web.service -p ActiveState --value 2>/dev/null)" == active ]] || abort 'Presentation service inactive'

# Refuse a release when local block/inode capacity is exhausted.
free_kib="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$free_kib" =~ ^[0-9]+$ ]] && (( free_kib >= 2097152 )) || abort 'Under 2 GiB free'

# The backend reports its immutable startup SHA; the local checkout's HEAD is
# NOT evidence of currently loaded broker code.
backend_sha="$(python3 - <<'PY'
import json, re, urllib.request
try:
    with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=6) as response:
        data=json.load(response)
    sha=data.get('backend_sha','')
except (OSError,ValueError,TypeError):
    sha=''
if not isinstance(sha,str) or not re.fullmatch(r'[0-9a-f]{40}',sha):
    raise SystemExit('Cannot verify running backend SHA')
print(sha)
PY
)" || abort 'Running backend identity unavailable'

timeout 90s git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
target="$(git rev-parse --verify 'refs/remotes/origin/main^{commit}')"
local_head="$(git rev-parse HEAD)"
[[ "$target" =~ ^[a-f0-9]{40}$ ]] || abort 'Invalid remote release SHA'
git merge-base --is-ancestor "$local_head" "$target" || abort 'Local branch diverged; no automatic merge'
git merge-base --is-ancestor "$backend_sha" "$target" || abort 'Running backend is not an ancestor of release'

# Before selecting any older fallback, check whether the reviewed compatible
# media UI is already live on BOTH local and Cloudflare routes. Source proof is
# commit-pinned and requires exact backend/process/installed-template identity.
# Execute from immutable target Git rather than local HEAD: the checkout must
# not be fast-forwarded into newer MFA Python source merely to check status.
if git cat-file -e "$target:scripts/check_presentation_noop.py" 2>/dev/null; then
  if python3 -c "$(git show "$target:scripts/check_presentation_noop.py")" "$backend_sha" "$target"; then
    exit 0
  fi
fi

# HTML is re-read from disk on every authorized media request. Any other
# backend runtime change cannot be deployed through this main-line publisher.
# If the active broker already runs the previously reviewed TV/Radio release,
# select that exact older approved presentation commit instead of bringing
# newer MFA Python code across the runtime boundary.
mapfile -d '' backend_paths < <(git diff --name-only -z --no-renames "$backend_sha" "$target" -- backend)
for path in "${backend_paths[@]}"; do
  if [[ "$path" == backend/app/* && "$path" != backend/app/media_templates/tv.html && "$path" != backend/app/media_templates/radio.html ]]; then
    if [[ "$backend_sha" == 56e9300fa23a6b33861dcb99431a8c5e3cf7f077 ]] &&
       git cat-file -e "$target:scripts/deploy_backend_compatible_media.sh" 2>/dev/null; then
      echo 'main includes newer backend runtime code; selecting pinned backend-compatible TV/Radio UI.'
      exec bash -c "$(git show "$target:scripts/deploy_backend_compatible_media.sh")"
    fi
    abort "Backend runtime changed: $path (requires coordinated rollout)"
  fi
done
for path in "${backend_paths[@]}"; do
    case "$path" in
        backend/app/media_templates/tv.html|backend/app/media_templates/radio.html) ;;
        backend/tests/test_telegram_login_upgrade.py) ;;  # Exact reviewed offline test only; never backend application code.
        *) abort "Backend runtime changed: $path (requires coordinated rollout)" ;;
    esac
done

# Existing frontend publisher checks critical transport/build contracts and
# exact gateway identity; reject obvious core contract mismatches before git ff.
for path in frontend/vite.config.ts frontend/buildBackendFingerprint.ts \
            frontend/src/utils/api.ts frontend/src/appearance/preferences.ts; do
    old_blob="$(git rev-parse --verify "$backend_sha:$path" 2>/dev/null)" || abort "Missing backend contract $path"
    new_blob="$(git rev-parse --verify "$target:$path" 2>/dev/null)" || abort "Missing target contract $path"
    [[ "$old_blob" == "$new_blob" ]] || abort "Changed core contract $path"
done

printf 'Deploying reviewed presentation: %s -> %s (backend stays %s)\n' \
    "${local_head:0:12}" "${target:0:12}" "${backend_sha:0:12}"
# Fast-forward updates the two tracked protected-media template files in the
# checkout. It preserves all untracked runtime files and never restarts services.
if [[ "$local_head" != "$target" ]]; then
    index_lock="$(git rev-parse --path-format=absolute --git-path index.lock)"
    [[ ! -e "$index_lock" && ! -L "$index_lock" ]] ||
      abort "Git index lock exists: $index_lock; establish ownership before retrying"
    echo 'Fast-forwarding reviewed source; no backend restart.'
    git merge --ff-only "$target"
fi

[[ "$(git rev-parse HEAD)" == "$target" ]] || abort 'Checkout did not reach reviewed target'
# Running backend's frozen SHA must not change during checkout.
actual_sha="$(curl -fsS --max-time 6 http://127.0.0.1:8000/api/v1/health/live | python3 -c 'import sys,json; print(json.load(sys.stdin).get("backend_sha",""))')" || abort 'Backend lost after fast-forward'
[[ "$actual_sha" == "$backend_sha" ]] || abort 'Backend restarted during presentation update; revalidate'

# The one-shot command is intentionally *prebuilt only*; it cannot stage its
# own UI while the systemd presentation manager might be building the same SHA.
# Ask that manager to stage the immutable release, then confirm both build
# identity files before promoting. This avoids concurrent writes to its
# committed-source workdir and leaves the last published release untouched.
release_ready() {
  TARGET_SHA="$target" python3 - <<'PYREADY'
import json, os, pathlib, re, sys
sha=os.environ['TARGET_SHA']
root=pathlib.Path('.runtime/stack/releases')
release=root/sha
if not re.fullmatch(r'[a-f0-9]{40}',sha) or release.is_symlink() or not release.is_dir():
    sys.exit(1)
for filename,key in (('sterling-build.json','sha'),
                     ('sterling-changelog.json','buildSha')):
    file=release/filename
    if file.is_symlink() or not file.is_file():
        sys.exit(1)
    try:
        value=json.loads(file.read_text()).get(key)
    except (OSError,ValueError,TypeError):
        sys.exit(1)
    if value != sha:
        sys.exit(1)
if (release/'index.html').is_symlink() or not (release/'index.html').is_file():
    sys.exit(1)
PYREADY
}

if ! release_ready; then
  echo 'No verified prebuilt UI: staging the immutable frontend independently.'
  # Do not rely on an old pinned web supervisor to build or accept new rules.
  # The helper uses a distinct temporary source tree and never swaps the
  # published pointer or stops/restarts running services.
  python3 scripts/stage_immutable_ui.py "$target" ||     abort 'Isolated frontend staging failed; inspect .runtime/stack/isolated-stage-build.log'
fi
release_ready || abort 'Isolated staging did not produce a release matching the reviewed SHA'

# An older pinned supervisor may republish an obsolete branch immediately
# after one-shot promotion. Activate a reviewed web-only manager tracking
# origin/main before publishing the new release. Broker PID must stay stable.
if PUBLISHER_SHA="$target" python3 - <<'PYMODE'
import json, os, subprocess, sys
try:
    data=json.loads(subprocess.check_output(['./sterling.sh','status'],timeout=12))
except (OSError,ValueError,subprocess.SubprocessError):
    raise SystemExit('Cannot inspect publisher settings')
if data.get('release_ref')=='origin/main' and data.get('release_auto_fetch') is True:
    sys.exit(0)
sys.exit(3)
PYMODE
then
  echo 'Presentation supervisor already tracks origin/main.'
else
  bash scripts/activate_reviewed_presentation.sh "$target"
fi

# Pin the one-shot publisher to the reviewed target even if remote advances.
STERLING_DEPLOY_EXPECTED_SHA="$target" \
    bash -c "$(git show "$target:scripts/promote_prebuilt_ui.sh")"

TARGET_SHA="$target" python3 - <<'PY'
import json, os, urllib.error, urllib.request
from scripts.release_probe import probe_headers
for url in ('http://127.0.0.1:5180/__sterling_web_health',
            'https://www.sterlinghq.me/__sterling_web_health'):
    request=urllib.request.Request(url, headers={'User-Agent':'Sterling-Presentation-Release/1', 'Accept':'application/json', **probe_headers(url)})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            status=json.load(response)
    except urllib.error.HTTPError as exc:
        raise SystemExit(
            f"NOT VERIFIED: {url} returned HTTP {exc.code}; "
            "inspect access policy or origin connectivity before retrying. "
            "Do not interpret a rejected probe as proof of a bad build."
        ) from None
    except (OSError, ValueError, TypeError) as exc:
        raise SystemExit(
            f"NOT VERIFIED: {url}: {type(exc).__name__}"
        ) from None
    published=status.get('release_commit')
    print(f'{url} : {published}')
    if published!=os.environ['TARGET_SHA']:
        raise SystemExit('NOT VERIFIED: publisher did not activate the reviewed release')
print('DEPLOYED: immutable UI and authorized media HTML, broker backend not restarted')
PY
