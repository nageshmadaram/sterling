#!/usr/bin/env bash
# Verify the exact desktop-only candidate on the existing host without publishing.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
cd "$HOME/Sterling"
ROOT="$PWD"
BASE=c8c30e39cdf85073c0dc7a14f2ff610e9bec1111
TARGET=b41d3902fe306d75e0c3cd3287f3fad346097da2
BRANCH=fix/desktop-drawer-published-parity-20261126
REF="refs/remotes/origin/$BRANCH"
CSS=frontend/src/components/kite/ClassicMobileNavigation.css
fail(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
service_pid(){ systemctl --user show "$1" -p MainPID --value; }
health_sha(){
  curl -fsS --max-time 10 "$1" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get(sys.argv[1],""))' "$2"
}
printf '=== Verify running release and service identity (read only) ===\n'
BACKEND_PID="$(service_pid sterling-backend.service)"
WEB_PID="$(service_pid sterling-web.service)"
[[ "$BACKEND_PID" =~ ^[1-9][0-9]*$ && "$WEB_PID" =~ ^[1-9][0-9]*$ ]] || fail 'Expected running services'
BACKEND="$(health_sha http://127.0.0.1:8000/api/v1/health/live backend_sha)" || fail 'Backend health unavailable'
UI="$(health_sha http://127.0.0.1:5180/__sterling_web_health release_commit)" || fail 'Frontend health unavailable'
[[ "$BACKEND" =~ ^[a-f0-9]{40}$ ]] || fail 'Backend identity unavailable'
printf 'Frontend=%s\nBackend=%s\nBackend PID=%s\nWeb PID=%s\n' "$UI" "$BACKEND" "$BACKEND_PID" "$WEB_PID"
[[ "$UI" == "$BASE" ]] || fail 'Published frontend identity differs from candidate base; rebase onto actual published release before deploying'
git fetch --no-tags origin "refs/heads/$BRANCH:$REF"
[[ "$(git rev-parse --verify "$REF^{commit}")" == "$TARGET" ]] || fail 'Remote candidate moved'
git merge-base --is-ancestor "$BASE" "$TARGET" || fail 'Candidate does not descend from published frontend'
python3 - "$BASE" "$TARGET" "$CSS" <<'PY'
import subprocess,sys
base,target,css=sys.argv[1:]
def git(*args):return subprocess.check_output(['git',*args])
actual=set(git('diff','--name-only','--no-renames',base,target).decode().splitlines())
expected={css,'frontend/src/components/kite/ClassicMobileNavigation.tsx','frontend/e2e/desktop-classic-drawer-css.spec.ts','frontend/e2e/desktop-classic-drawer.spec.ts','frontend/playwright.desktop-drawer.config.ts'}
assert actual==expected,(actual,expected)
old=git('show',base+':'+css); new=git('show',target+':'+css)
assert new.startswith(old),'Original mobile stylesheet changed'
assert b'@media (width > 900px)' in new[len(old):]
print('PASS: exact five-file allowlist; original mobile stylesheet byte-identical; desktop breakpoint present')
PY
printf '=== Select isolated build location ===\n'
QA_ROOT="$(realpath -e "$ROOT/.runtime")"
if [[ -n "${STERLING_DESKTOP_QA_ROOT:-}" ]]; then
  [[ "$STERLING_DESKTOP_QA_ROOT" == /* && -d "$STERLING_DESKTOP_QA_ROOT" && ! -L "$STERLING_DESKTOP_QA_ROOT" ]] || fail 'QA root must be an existing absolute non-symlink directory'
  QA_ROOT="$(realpath -e "$STERLING_DESKTOP_QA_ROOT")"
  FSTYPE="$(findmnt -n -T "$QA_ROOT" -o FSTYPE)"
  [[ "$FSTYPE" =~ ^(ext4|xfs|btrfs)$ ]] || fail 'Use an existing mounted Linux filesystem for QA'
  [[ "$(stat -c %d "$QA_ROOT")" != "$(stat -c %d "$ROOT")" ]] || fail 'Requested external QA root is not on a separate mounted filesystem'
fi
FREE="$(df -Pk "$QA_ROOT" | awk 'NR==2{print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 4194304 )) || fail 'Less than 4 GiB free in QA location; use existing mounted external storage'
EVIDENCE="$(mktemp -d "$QA_ROOT/desktop-drawer-qa-XXXXXXXX")"
chmod 700 "$EVIDENCE"
printf 'EVIDENCE=%s\n' "$EVIDENCE"
trap 'rc=$?; printf "QA_EXIT=%s EVIDENCE=%s\n" "$rc" "$EVIDENCE"' EXIT
mkdir "$EVIDENCE/source"
git archive "$TARGET" frontend | tar -xf - -C "$EVIDENCE/source"
FRONT="$EVIDENCE/source/frontend"
[[ -f "$FRONT/package-lock.json" ]] || fail 'Immutable frontend archive missing package lock'
CHROME=""
for name in chromium chromium-browser google-chrome google-chrome-stable; do
  if command -v "$name" >/dev/null; then CHROME="$(command -v "$name")"; break; fi
done
[[ -x "$CHROME" ]] || fail 'No installed Chromium/Chrome executable'
printf '=== Dependency installation, build and browser regression ===\n'
# Keep npm/build/test processes away from production environment variables.
run_clean(){
  env -i PATH="$PATH" HOME="$HOME" USER="${USER:-}" LANG=C.UTF-8 \
    CI=1 STERLING_BUILD_SHA="$TARGET" VITE_API_BASE_URL='' \
    PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH="$CHROME" \
    "$@"
}
cd "$FRONT"
run_clean npm ci --no-audit --no-fund >"$EVIDENCE/npm-ci.log" 2>&1 || { tail -35 "$EVIDENCE/npm-ci.log"; fail 'npm ci failed'; }
run_clean npm run build >"$EVIDENCE/build.log" 2>&1 || { tail -50 "$EVIDENCE/build.log"; fail 'Frontend build failed'; }
python3 - "$TARGET" <<'PY'
import json,sys
from pathlib import Path
for name,key in [('sterling-build.json','sha'),('sterling-changelog.json','buildSha')]:
    assert json.loads((Path('dist')/name).read_text()).get(key)==sys.argv[1],name
print('PASS: both immutable frontend build identities')
PY
run_clean ./node_modules/.bin/vitest run src/components/kite/__tests__/ClassicMobileNavigation.test.tsx >"$EVIDENCE/unit.log" 2>&1 || { tail -60 "$EVIDENCE/unit.log"; fail 'Navigation unit regression failed'; }
run_clean ./node_modules/.bin/playwright test -c playwright.desktop-drawer.config.ts >"$EVIDENCE/browser.log" 2>&1 || { tail -80 "$EVIDENCE/browser.log"; fail 'Desktop browser regression failed'; }
tail -20 "$EVIDENCE/unit.log"
tail -25 "$EVIDENCE/browser.log"
cd "$ROOT"
[[ "$(service_pid sterling-backend.service)" == "$BACKEND_PID" ]] || fail 'Backend PID changed during QA'
[[ "$(service_pid sterling-web.service)" == "$WEB_PID" ]] || fail 'Web PID changed during QA'
[[ "$(health_sha http://127.0.0.1:8000/api/v1/health/live backend_sha)" == "$BACKEND" ]] || fail 'Backend identity changed during QA'
[[ "$(health_sha http://127.0.0.1:5180/__sterling_web_health release_commit)" == "$UI" ]] || fail 'Published UI changed during QA'
printf 'PASS: desktop candidate %s build + navigation unit + browser QA; mobile CSS preserved\n' "$TARGET"
printf 'PASS: running frontend/backend identities and service PIDs unchanged\n'
printf 'VERIFIED_ONLY: no deployment performed. EVIDENCE=%s\n' "$EVIDENCE"
