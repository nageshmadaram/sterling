#!/usr/bin/env bash
# Exact-SHA navigation UX verification; NEVER pushes, merges, deploys or changes broker state.
# Run: bash docs/qa/2026-11-21/navigation_ux_verify_only.sh <feature-branch> <40-char-SHA>
set -Eeuo pipefail
export GIT_PAGER=cat PAGER=cat SYSTEMD_PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
SOURCE="${1:?Provide the feature branch name}"
TARGET="${2:?Provide the exact candidate SHA}"
[[ "$SOURCE" =~ ^[a-zA-Z0-9._/-]+$ && "$SOURCE" != *..* ]] || {
  echo "INVALID_SOURCE_BRANCH" >&2; exit 2;
}
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || {
  echo "INVALID_TARGET_SHA" >&2; exit 2;
}
REF="refs/remotes/origin/$SOURCE"
git fetch --no-tags origin "refs/heads/$SOURCE:$REF"
[[ "$(git rev-parse "$REF")" == "$TARGET" ]] || {
  echo "BLOCKED: feature head changed. Re-review exact SHA." >&2; exit 2;
}
FREE="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && ((FREE>=2097152)) || {
  echo "BLOCKED: less than 2GiB free for isolated test build" >&2; exit 2;
}
# Preserve complete stdout/stderr from all gates (including early Vitest failures).
QA_DIR="$ROOT/.runtime/qa/navigation-ux-$TARGET"
mkdir -p "$QA_DIR"
exec > >(tee "$QA_DIR/verify.log") 2>&1
echo "QA_CONSOLE_LOG=$QA_DIR/verify.log"
WORK="$(mktemp -d /tmp/sterling-nav-test-only-XXXXXXXX)"
cleanup(){
  # Retain browser traces/screenshots outside the isolated worktree.
  QA_DIR="$ROOT/.runtime/qa/navigation-ux-$TARGET"
  if [[ -d "$WORK/source/frontend/test-results" ]]; then
    mkdir -p "$QA_DIR" &&
      cp -a "$WORK/source/frontend/test-results" "$QA_DIR/" ||
      echo "WARNING: unable to retain browser test artifacts" >&2
    echo "QA_ARTIFACTS=$QA_DIR"
  fi
  git worktree remove --force "$WORK/source" >/dev/null 2>&1 || true
  rm -rf -- "$WORK"
}
trap cleanup EXIT
git worktree add --detach "$WORK/source" "$TARGET"
[[ "$(git -C "$WORK/source" rev-parse HEAD)" == "$TARGET" ]] || exit 2
cd "$WORK/source/frontend"

echo "=== EXACT-SHA TYPESCRIPT AND FRONTEND BUILD ==="
npm ci --no-audit --no-fund
npm run build

echo "=== COMPONENT REGRESSIONS ==="
npx --no-install vitest run \
  src/hooks/useNavigationSwipe.test.tsx \
  src/components/navigation/MobileSheetPanel.test.tsx \
  src/components/kite/__tests__/KiteExpandableSheet.test.tsx \
  src/components/kite/__tests__/KiteSessionGuardCard.test.tsx \
  src/components/kite/__tests__/WorkspaceInformationWindow.test.tsx \
  src/components/kite/__tests__/NotificationCentre.test.tsx \
  src/components/kite/__tests__/ProfileMenu.stellar.test.tsx \
  src/components/kite/__tests__/ClassicMobileNavigation.test.tsx \
  src/components/stellar/__tests__/StellarAppShell.test.tsx \
  src/components/__tests__/WorkspaceDialog.sheet.test.tsx

echo "=== MOBILE CHROMIUM ==="
npx --no-install playwright test -c playwright.navigation-ux.config.ts \
  --project=mobile-chromium \
  e2e/navigation-ux-parity.spec.ts \
  e2e/mobile-overlays-pr-report.spec.ts \
  e2e/kite-footer-sheets.spec.ts \
  e2e/stellar-account.spec.ts \
  e2e/lightv2-release.spec.ts \
  e2e/workspace-start-screen.spec.ts \
  e2e/application-navigation.spec.ts

echo "=== DESKTOP CHROMIUM ==="
npx --no-install playwright test -c playwright.navigation-ux.config.ts \
  --project=desktop-chromium \
  e2e/navigation-ux-parity.spec.ts \
  e2e/stellar-account.spec.ts \
  e2e/lightv2-release.spec.ts \
  e2e/workspace-start-screen.spec.ts \
  e2e/application-navigation.spec.ts

echo "=== IPHONE WEBKIT: TRUE BROWSER ENGINE, NOT USER-AGENT EMULATION ==="
npx --no-install playwright test -c playwright.navigation-ux.config.ts \
  --project=iphone-webkit -g 'iPhone Safari host shell' \
  e2e/mobile-overlays-pr-report.spec.ts

echo "=== ECHO/SPACE MEDIA ==="
npm run check:media-tests
# Prevent an inherited base URL or occupied 5188 from testing another checkout.
# The preview server reads the exact worktree's private media templates.
unset MEDIA_BASE_URL
MEDIA_PREVIEW_PORT="$(python3 - <<'PY'
import socket
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    print(sock.getsockname()[1])
PY
)"
export MEDIA_PREVIEW_PORT
echo "ISOLATED_MEDIA_PREVIEW_PORT=$MEDIA_PREVIEW_PORT"
npx --no-install playwright test -c playwright.media.config.ts e2e/media/library.spec.ts

npx --no-install playwright test -c playwright.media.config.ts \
  --browser=webkit -g 'iPhone' e2e/media/library.spec.ts

cd "$ROOT"
echo "TEST_ONLY_PASS=$TARGET"
echo "NO_PUBLICATION_ATTEMPTED"
