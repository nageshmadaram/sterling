#!/usr/bin/env bash
# Isolated source-only invisible-Back and clickable breadcrumb acceptance.
# Runs on a disposable worktree; never restarts the live backend or publishes.
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel)"
TARGET="${1:?Usage: verify_mobile_utility_navigation.sh <exact-40-char-SHA>}"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || { echo 'INVALID_SHA' >&2; exit 2; }
git -C "$ROOT" cat-file -e "$TARGET^{commit}"
FREE_KIB="$(df -Pk "$ROOT" | awk 'END{print $4}')"
if (( FREE_KIB < 2097152 )); then
  echo 'BLOCKED: less than 2 GiB available for isolated frontend build' >&2
  exit 2
fi
TMP="$(mktemp -d /tmp/sterling-mobile-nav-XXXXXXXX)"
cleanup(){
  git -C "$ROOT" worktree remove --force "$TMP/source" >/dev/null 2>&1 || true
  rm -rf -- "$TMP"
}
trap cleanup EXIT
git -C "$ROOT" worktree add --detach "$TMP/source" "$TARGET"
test "$(git -C "$TMP/source" rev-parse HEAD)" = "$TARGET"
cd "$TMP/source/frontend"
echo '=== EXACT-SHA FRONTEND TYPESCRIPT + PRODUCTION BUILD ==='
npm ci --no-audit --no-fund
npm run build
echo '=== RELEASES COMPONENT PERMISSION AND NAVIGATION TESTS ==='
npx --no-install vitest run src/components/navigation/__tests__/RouteBreadcrumbs.test.tsx src/components/kite/__tests__/ReleasesWorkspace.test.tsx src/pages/__tests__/WorkspaceRouter.test.tsx
echo '=== SYNTHETIC MOBILE BREADCRUMBS, FOOTERS AND BROWSER BACK ==='
npx --no-install playwright test --config=playwright.sterling-v3.config.ts \
  --project=chromium e2e/mobile-overlays-pr-report.spec.ts
echo "INVISIBLE_BACK_BREADCRUMB_SOURCE_ACCEPTANCE_PASS=$TARGET"
echo 'No production backend, broker or public frontend was modified.'
