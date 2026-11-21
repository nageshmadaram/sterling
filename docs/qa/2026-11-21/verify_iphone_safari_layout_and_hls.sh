#!/usr/bin/env bash
# Offline, immutable iPhone Space/Echo + SterlingHQ shell regression acceptance.
# Never modifies operator checkout, running backend, release branch or public URLs.
set -Eeuo pipefail
export GIT_PAGER=cat
fail(){ echo "BLOCKED: $*" >&2; exit 2; }
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BASE="1d7da860ff0d7d19ca0e1b1cda12afd1869e5c7d"
TARGET="e2bc022b72599473f0f0ee1136150ec54036c659"
BRANCH="fix/iphone-safari-layout-consistency-20261121"
RELEASE="release/mobile-releases-navigation-compatible-backend-da354780-20261120"
echo '=== EXACT COMMIT AND RELEASE PREFLIGHT ==='
git fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
git fetch --no-tags origin "refs/heads/$RELEASE:refs/remotes/origin/$RELEASE"
[[ "$(git rev-parse "origin/$BRANCH")" == "$TARGET" ]] || fail 'Candidate moved'
[[ "$(git rev-parse "origin/$RELEASE")" == "$BASE" ]] || fail 'Published branch changed'
git merge-base --is-ancestor "$BASE" "$TARGET" || fail 'Candidate not fast-forward'
python3 - "$BASE" "$TARGET" <<'PY'
import subprocess,sys
base,target=sys.argv[1:]
changed=set(subprocess.check_output(['git','diff','--name-only',base,target],text=True).splitlines())
allowed={
 'backend/app/media_templates/tv.html',
 'frontend/index.html',
 'frontend/media/ios-safari.css',
 'frontend/src/styles/mobileSurfaceFixes.css',
 'frontend/e2e/media/library.spec.ts',
 'frontend/e2e/mobile-overlays-pr-report.spec.ts'
}
assert changed==allowed,(sorted(changed),sorted(allowed))
print('SOURCE_PROOF_PASS: media template + iPhone CSS + tests only')
PY
df -Pk "$ROOT" | awk 'NR==2 {if ($4<2097152) exit 1}' || fail 'Under 2 GiB disk reserve'
TEMP="$(mktemp -d /tmp/sterling-iphone-layout-qa.XXXXXXXX)"
cleanup(){ git worktree remove --force "$TEMP/source" >/dev/null 2>&1 || true; rm -rf -- "$TEMP"; }
trap cleanup EXIT
git worktree add --detach "$TEMP/source" "$TARGET"
cd "$TEMP/source/frontend"
echo '=== OFFLINE MEDIA EXPORT AND FRONTEND TYPECHECK ==='
npm ci --no-audit --no-fund
npm run media:exports
grep -Fq 'Safari-only alignment for the actual visible iframe viewport' ../sterling-iptv/sterling-iptv.html || fail 'Standalone TV iOS CSS missing'
grep -Fq 'id="mobile-unmute-pill"' ../sterling-iptv/sterling-iptv.html || fail 'Native TV unmute control missing'
grep -Fq 'Safari-only alignment for the actual visible iframe viewport' ../sterling-radio/sterling-radio.html || fail 'Standalone Radio iOS CSS missing'
npm run check:media-tests
npm run build
echo '=== CHROMIUM IPHONE MEDIA + HOST REGRESSION ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=chromium -g 'iPhone (native TV HLS|Space player|Echo artwork)'
# All desktop/mobile navigation regressions include non-iOS parity checks.
CI=1 npx playwright test -c playwright.sterling-v3.config.ts --project=chromium e2e/mobile-overlays-pr-report.spec.ts
echo '=== WEBKIT IPHONE MEDIA + HOST REGRESSION ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=webkit -g 'iPhone (native TV HLS|Space player|Echo artwork)'
CI=1 npx playwright test -c playwright.sterling-v3.config.ts --project=webkit -g 'iPhone Safari host shell|non-iOS browser keeps'
echo "IPHONE_SAFARI_LAYOUT_HLS_ACCEPTANCE_PASS=$TARGET"
echo 'NO_DEPLOYMENT_OR_PRODUCTION_CHANGE_PERFORMED'
