#!/usr/bin/env bash
# Offline, immutable iPhone Space/Echo + SterlingHQ shell regression acceptance.
# Never modifies operator checkout, running backend, release branch or public URLs.
set -Eeuo pipefail
export GIT_PAGER=cat
fail(){ echo "BLOCKED: $*" >&2; exit 2; }
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BASE="8700fd0bfea55a902cbb97b1fb9cbf7f767b715d"
TARGET="aa315feb61b71b2f71b33820e98ce8c7c05e3ea2"
BRANCH="fix/iphone-safari-layout-reconciled-20261123"
RELEASE="release/mobile-releases-navigation-compatible-backend-da354780-20261120"
echo '=== EXACT COMMIT AND RELEASE PREFLIGHT ==='
git fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
git fetch --no-tags origin "refs/heads/$RELEASE:refs/remotes/origin/$RELEASE"
[[ "$(git rev-parse "origin/$BRANCH")" == "$TARGET" ]] || fail 'Candidate moved'
RELEASE_HEAD="$(git rev-parse "origin/$RELEASE")"
git merge-base --is-ancestor "$BASE" "$RELEASE_HEAD" || fail 'Release history changed non-fast-forward: reconcile before QA'
if [[ "$RELEASE_HEAD" != "$BASE" ]]; then
  echo "WARNING: release branch advanced to $RELEASE_HEAD after this candidate."
  echo 'VERIFY_ONLY_NOT_RELEASE_APPROVED=1'
fi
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
# Use only reproducible package caches to recover disk. Never delete backups,
# QA evidence, browser binaries, source worktrees or published UI artifacts.
free_kib(){ df -Pk "$ROOT" | awk 'NR==2 {print $4}'; }
FREE="$(free_kib)"
[[ "$FREE" =~ ^[0-9]+$ ]] || fail 'Unable to measure disk availability'
echo "DISK_FREE_BEFORE_KIB=$FREE"
if (( FREE < 2097152 )); then
  echo '=== SAFE PACKAGE CACHE CLEANUP (NO APP OR QA DATA DELETED) ==='
  npm cache clean --force || echo 'WARN: npm cache cleanup failed'
  python3 -m pip cache purge || echo 'WARN: pip cache cleanup unavailable'
  if command -v uv >/dev/null 2>&1; then
    uv cache clean || echo 'WARN: uv cache cleanup failed'
  fi
  FREE="$(free_kib)"
  echo "DISK_FREE_AFTER_CACHE_CLEAN_KIB=$FREE"
fi
if (( FREE < 2097152 )); then
  echo '=== DISK DIAGNOSTICS (READ ONLY) ==='
  df -h "$ROOT"
  du -sh "$HOME/.npm/_cacache" "$HOME/.cache/pip" "$HOME/.cache/uv" "$ROOT/.runtime/qa" "$ROOT/frontend/dist" "$ROOT/frontend/node_modules" "$HOME/.cache/ms-playwright" 2>/dev/null || true
  fail 'Still under 2 GiB: retained evidence and running app were not deleted'
fi
TEMP="$(mktemp -d /tmp/sterling-iphone-layout-qa.XXXXXXXX)"
cleanup(){
  code=$?
  if ((code != 0)) && [[ -d "$TEMP/source/frontend/test-results" ]]; then
    # Preserve Playwright screenshots/traces before removing the disposable
    # source tree so a blocked run is diagnosable, without touching production.
    evidence="$ROOT/.runtime/qa/iphone-safari-$(date +%Y%m%d-%H%M%S)-$BASHPID"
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
