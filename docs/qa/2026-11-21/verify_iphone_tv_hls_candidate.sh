#!/usr/bin/env bash
# Isolated, fail-closed iPhone native HLS media acceptance.
# Does NOT modify the running checkout, publisher, broker, media HTML,
# release branch or Cloudflare deployment.
set -Eeuo pipefail
export GIT_PAGER=cat
abort(){ printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BASE=1d7da860ff0d7d19ca0e1b1cda12afd1869e5c7d
TARGET=6dd5ac99a41107bddffd321910fdb98c0a1055b0
BRANCH=fix/iphone-tv-native-hls-release-compatible-20261121
echo '=== PINNED SOURCE PROOF ==='
git fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
git fetch --no-tags origin 'refs/heads/release/mobile-releases-navigation-compatible-backend-da354780-20261120:refs/remotes/origin/release/mobile-releases-navigation-compatible-backend-da354780-20261120'
test "$(git rev-parse "refs/remotes/origin/$BRANCH")" = "$TARGET" || abort 'Candidate branch has moved'
test "$(git rev-parse refs/remotes/origin/release/mobile-releases-navigation-compatible-backend-da354780-20261120)" = "$BASE" || abort 'Presentation base has moved; reconcile before testing'
git merge-base --is-ancestor "$BASE" "$TARGET" || abort 'Candidate is not a fast-forward from approved presentation'
EXPECTED="$(printf 'backend/app/media_templates/tv.html\nfrontend/e2e/media/library.spec.ts')"
CHANGED="$(git diff --name-only "$BASE" "$TARGET")"
test "$CHANGED" = "$EXPECTED" || abort 'Unexpected source changes: not media-template/test only'
df -Pk "$ROOT" | awk 'NR==2 {if($4<2097152)exit 1}' || abort 'Under 2 GiB free on host'
TEMP="$(mktemp -d /tmp/sterling-iphone-tv-qa.XXXXXXXX)"
cleanup(){ git worktree remove --force "$TEMP/source" >/dev/null 2>&1 || true; rm -rf -- "$TEMP"; }
trap cleanup EXIT
git worktree add --detach "$TEMP/source" "$TARGET"
cd "$TEMP/source/frontend"
echo '=== ISOLATED DEPENDENCIES AND MEDIA EXPORT ==='
npm ci --no-audit --no-fund
npm run media:exports
grep -Fq 'id="mobile-unmute-pill"' ../sterling-iptv/sterling-iptv.html || abort 'Standalone TV export missing native unmute control'
echo '=== VALIDATE PRIVATE TV INLINE SCRIPTS ==='
python3 - <<'PY'
from pathlib import Path
import re,subprocess
html=Path('../backend/app/media_templates/tv.html').read_text()
sources=[s for s in re.findall(r'<script\b[^>]*>(.*?)</script\s*>',html,re.I|re.S) if s.strip()]
for i,source in enumerate(sources):
    result=subprocess.run(['node','--check','-'],input=source,text=True,capture_output=True)
    if result.returncode:raise SystemExit(f'Inline script {i+1} is invalid: {result.stderr}')
print(f'PASS: {len(sources)} inline TV scripts')
PY
echo '=== TYPESCRIPT AND PRODUCTION BUILD ==='
npm run check:media-tests
npm run build
echo '=== DETERMINISTIC IPHONE HLS BROWSER CONTRACT (CHROMIUM) ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=chromium -g 'iPhone native TV HLS'
echo '=== SAFARI ENGINE CONTRACT (WEBKIT) ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=webkit -g 'iPhone native TV HLS'
echo "IPHONE_TV_HLS_ACCEPTANCE_PASS=$TARGET"
echo 'NO_PRODUCTION_FILES_OR_SERVICES_CHANGED'
