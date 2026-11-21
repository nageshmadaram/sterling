#!/usr/bin/env bash
# Offline, immutable iPhone Space/Echo + SterlingHQ shell regression acceptance.
# Never modifies operator checkout, running backend, release branch or public URLs.
set -Eeuo pipefail
export GIT_PAGER=cat
fail(){ echo "BLOCKED: $*" >&2; exit 2; }
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BASE="1d7da860ff0d7d19ca0e1b1cda12afd1869e5c7d"
TARGET="e1b993da57fd70f141beed5891d9946d014efb77"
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
 'frontend/e2e/mobile-overlays-pr-report.spec.ts',
 'frontend/playwright.media.config.ts',
 'frontend/scripts/serve-media-preview.mjs'
}
assert changed==allowed,(sorted(changed),sorted(allowed))
print('SOURCE_PROOF_PASS: iPhone CSS, native HLS template, media preview harness + tests only')
PY
df -Pk "$ROOT" | awk 'NR==2 {if ($4<2097152) exit 1}' || fail 'Under 2 GiB disk reserve'
TEMP="$(mktemp -d /tmp/sterling-iphone-layout-qa.XXXXXXXX)"
cleanup(){
  code=$?
  if ((code != 0)) && [[ -d "$TEMP/source/frontend/test-results" ]]; then
    # Preserve Playwright screenshots/traces before removing the disposable
    # source tree so a blocked run is diagnosable, without touching production.
    evidence="$ROOT/.runtime/qa/iphone-safari-$(date +%Y%m%d-%H%M%S)-$"
    if mkdir -p "$evidence" && cp -a "$TEMP/source/frontend/test-results/." "$evidence/"; then
      echo "FAILED_TEST_EVIDENCE=$evidence"
    else
      echo 'WARN: could not preserve browser failure artifacts' >&2
    fi
  fi
  git worktree remove --force "$TEMP/source" >/dev/null 2>&1 || true
  rm -rf -- "$TEMP"
}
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
# A running Sterling media preview or another QA session may own port 5188.
# Pick a free loopback port in this disposable worktree. CI=1 prevents silently
# trusting another server if the selected port is raced/occupied.
unset MEDIA_BASE_URL
MEDIA_PREVIEW_PORT="$(python3 - <<'PY'
import socket
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    print(sock.getsockname()[1])
PY
)"
export MEDIA_PREVIEW_PORT
[[ "$MEDIA_PREVIEW_PORT" =~ ^[0-9]+$ ]] || fail 'No isolated media preview port'
echo "ISOLATED_MEDIA_PREVIEW=http://127.0.0.1:$MEDIA_PREVIEW_PORT"
echo '=== CHROMIUM IPHONE MEDIA + HOST REGRESSION ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=chromium -g 'iPhone (native TV HLS|Space player|Echo artwork)'
# Verify full Radio/TV behavior on the accepted Android/Chromium path as well
# as all dedicated iPhone viewport checks. Do not change Android output.
echo '=== COMPLETE CHROMIUM RADIO/TV MEDIA REGRESSION ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=chromium
echo '=== FULL CHROMIUM MOBILE NAVIGATION REGRESSION ==='
CI=1 npx playwright test -c playwright.sterling-v3.config.ts --project=chromium e2e/mobile-overlays-pr-report.spec.ts
echo '=== WEBKIT IPHONE MEDIA + HOST REGRESSION ==='
CI=1 npx playwright test -c playwright.media.config.ts --browser=webkit -g 'iPhone (native TV HLS|Space player|Echo artwork)'
CI=1 npx playwright test -c playwright.sterling-v3.config.ts --project=webkit -g 'iPhone Safari host shell|non-iOS browser keeps'
echo "IPHONE_SAFARI_LAYOUT_HLS_ACCEPTANCE_PASS=$TARGET"
echo 'NO_DEPLOYMENT_OR_PRODUCTION_CHANGE_PERFORMED'
