#!/usr/bin/env bash
# Source-only, isolated validation for the personal GitHub OAuth integration.
# No backend restart, broker orders, GitHub token, service changes or deployment.
set -Eeuo pipefail

ROOT="$(git rev-parse --show-toplevel)"
TARGET="${1:?Usage: verify_github_personal_oauth.sh <40-hex-commit>}"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || { echo 'INVALID_SHA' >&2; exit 2; }
git -C "$ROOT" cat-file -e "$TARGET^{commit}"

FREE_KIB="$(df -Pk "$ROOT" | awk 'END{print $4}')"
if (( FREE_KIB < 2097152 )); then
  echo "BLOCKED: less than 2 GiB free for isolated build" >&2
  exit 2
fi

TMP="$(mktemp -d /tmp/sterling-github-oauth-XXXXXXXX)"
cleanup() {
  git -C "$ROOT" worktree remove --force "$TMP/source" >/dev/null 2>&1 || true
  rm -rf -- "$TMP"
}
trap cleanup EXIT
git -C "$ROOT" worktree add --detach "$TMP/source" "$TARGET"
test "$(git -C "$TMP/source" rev-parse HEAD)" = "$TARGET"

if [[ -n "${STERLING_TEST_PYTHON:-}" ]]; then
  PY="$STERLING_TEST_PYTHON"
elif [[ -x "$ROOT/backend/.venv/bin/python" ]]; then
  PY="$ROOT/backend/.venv/bin/python"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
else
  PY=python3
fi

# Explicit disposable stores take precedence over anything inherited from the
# operator shell; the tests/conftest.py fixture also rejects production stores.
mkdir -p "$TMP/shadow"
cd "$TMP/source/backend"
echo '=== BACKEND OFFLINE SECURITY / ROLE / REPOSITORY TESTS ==='
env \
  STERLING_UNDER_TEST=1 \
  STERLING_DB_PATH="$TMP/oauth-test.db" \
  STERLING_AUDIT_LOG="$TMP/oauth-test-audit.jsonl" \
  STERLING_SHADOW_DIR="$TMP/shadow" \
  ENVIRONMENT=development \
  "$PY" -m pytest -q \
    tests/test_github_user_oauth.py \
    tests/test_configuration_policy.py \
    tests/test_pull_request_report.py \
    tests/test_github_delivery.py \
    tests/test_github_app_connection.py \
    tests/test_github_release_control.py \
    tests/test_release_tracker_index.py \
    ../scripts/tests/test_github_oauth_rollout.py \
    ../scripts/tests/test_inspect_oauth_maintenance_evidence.py

cd "$TMP/source/frontend"
echo '=== ISOLATED FRONTEND PRODUCTION BUILD ==='
npm ci --no-audit --no-fund
npm run build

echo '=== PER-USER CONNECTION AND MOBILE UI TESTS ==='
npx --no-install vitest run \
  src/components/github/__tests__/GitHubAccountConnection.test.tsx \
  src/components/kite/__tests__/ReleasesWorkspace.test.tsx \
  src/components/kite/__tests__/DeliveryFlowView.test.tsx \
  src/components/admin/__tests__/Administration.test.tsx \
  src/components/kite/ReleaseTrackerPane.test.tsx \
  src/components/kite/__tests__/ReleaseControlPanel.test.tsx

echo '=== MOCK-API MOBILE BROWSER TESTS ==='
npx --no-install playwright test \
  --config=playwright.sterling-v3.config.ts \
  --project=chromium \
  e2e/mobile-overlays-pr-report.spec.ts

echo "PERSONAL_GITHUB_SOURCE_ACCEPTANCE_PASS=$TARGET"
echo 'Real GitHub App registration, secret configuration, user authorization and production backend promotion remain separately required.'
