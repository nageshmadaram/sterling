#!/usr/bin/env bash
# Development UI-only acceptance + exact-SHA publication, no broker operations.
# Usage: bash <(git show <SHA>:docs/qa/2026-11-21/navigation_ux_accept_and_publish.sh) <SHA>
set -Eeuo pipefail
export GIT_PAGER=cat PAGER=cat SYSTEMD_PAGER=cat
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
TARGET="${1:?Provide the exact navigation-UX candidate commit SHA}"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || { echo "INVALID_TARGET_SHA" >&2; exit 2; }
SOURCE=feature/navigation-ux-overhaul-main-20261121
ACTIVE=release/mobile-releases-navigation-compatible-backend-da354780-20261120
SOURCE_REF="refs/remotes/origin/$SOURCE"
ACTIVE_REF="refs/remotes/origin/$ACTIVE"

git fetch --no-tags origin "refs/heads/$SOURCE:$SOURCE_REF" "refs/heads/$ACTIVE:$ACTIVE_REF"
[[ "$(git rev-parse "$SOURCE_REF")" == "$TARGET" ]] || {
  echo "BLOCKED: feature head changed" >&2; exit 2;
}
BASE="$(git rev-parse "$ACTIVE_REF")"
git merge-base --is-ancestor "$BASE" "$TARGET" || {
  echo "BLOCKED: not a fast-forward of the compatible frontend" >&2; exit 2;
}
CHANGED="$(git diff --name-only "$BASE" "$TARGET")"
while IFS= read -r p; do
  [[ -z "$p" ]] && continue
  case "$p" in
    frontend/*|docs/*) ;;
    backend/app/media_templates/tv.html)
      echo "BLOCKED: TV template is backend-owned. Run navigation_ux_verify_only.sh for source checks; a separate audited media-template rollout is required." >&2
      exit 2 ;;
    *)
      echo "BLOCKED: non-presentation source $p" >&2
      exit 2 ;;
  esac
done <<< "$CHANGED"
FREE="$(df -Pk . | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && ((FREE>=2097152)) || {
  echo "BLOCKED: less than 2GiB free for isolated test build" >&2; exit 2;
}

WORK="$(mktemp -d /tmp/sterling-nav-ux-XXXXXXXX)"
cleanup(){
  git worktree remove --force "$WORK/source" >/dev/null 2>&1 || true
  rm -rf -- "$WORK"
}
trap cleanup EXIT
git worktree add --detach "$WORK/source" "$TARGET"
[[ "$(git -C "$WORK/source" rev-parse HEAD)" == "$TARGET" ]] || exit 2
cd "$WORK/source/frontend"

echo "=== EXACT-COMMIT TYPESCRIPT + FRONTEND BUNDLE ==="
npm ci --no-audit --no-fund
npm run build

echo "=== TARGETED ISOLATED COMPONENT REGRESSIONS ==="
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

echo "=== BROWSER: MOBILE 375/390/430 AND DESKTOP 1280/1600/1920 ==="
npx --no-install playwright test -c playwright.navigation-ux.config.ts \
  --project=mobile-chromium \
  e2e/navigation-ux-parity.spec.ts \
  e2e/mobile-overlays-pr-report.spec.ts \
  e2e/kite-footer-sheets.spec.ts \
  e2e/stellar-account.spec.ts \
  e2e/lightv2-release.spec.ts \
  e2e/workspace-start-screen.spec.ts \
  e2e/application-navigation.spec.ts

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

echo "=== MEDIA: STATIC CHECK + INTERACTIVE SHEET FLOWS ==="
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
npx --no-install playwright test -c playwright.media.config.ts \
  e2e/media/library.spec.ts

npx --no-install playwright test -c playwright.media.config.ts \
  --browser=webkit -g 'iPhone' e2e/media/library.spec.ts

cd "$ROOT"
echo "=== PUBLICATION: ONLY AFTER ALL SOURCE AND BROWSER CHECKS PASSED ==="
[[ "$(git rev-parse "$ACTIVE_REF")" == "$BASE" ]] || {
  echo "BLOCKED: local release ref moved; refresh review" >&2; exit 2;
}
# A protected GitHub release branch may reject direct push. If so, do not
# bypass its controls or modify the web host; merge the verified PR instead.
git push origin "$TARGET:refs/heads/$ACTIVE"
git fetch --no-tags origin "refs/heads/$ACTIVE:$ACTIVE_REF"
[[ "$(git rev-parse "$ACTIVE_REF")" == "$TARGET" ]] || exit 2

touch .runtime/stack/trigger-fetch
for _ in $(seq 1 48); do
  STATUS="$(./sterling.sh status)" || break
  if STATUS="$STATUS" TARGET="$TARGET" python3 - <<'PY'
import json,os,sys
s=json.loads(os.environ["STATUS"]);target=os.environ["TARGET"]
keys=("release_commit","local_release_commit","dev_release_commit","cloudflare_release_commit")
ok=(all(s.get(k)==target for k in keys) and s.get("manager_running") is True
    and s.get("gateway_running") is True)
if ok:
    print("DEVELOPMENT_UI_PUBLISHED_AND_VERIFIED="+target)
    sys.exit(0)
if s.get("release_check_result")=="blocked" and s.get("release_target_commit")==target:
    print("PUBLICATION_BLOCKED="+str(s.get("release_failure_reason")))
    sys.exit(2)
sys.exit(1)
PY
  then exit 0;fi
  sleep 5
done
echo "PUBLICATION_UNVERIFIED: last known status follows"
./sterling.sh status || true
exit 2
