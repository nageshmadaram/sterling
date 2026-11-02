#!/usr/bin/env bash
# Offline, source-pinned security checks only; never deploys or contacts Kite.
set -Eeuo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
EXPECTED="${1:-}"
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ ]] || { echo "STOP: supply reviewed 40-character PR head SHA"; exit 2; }
CURRENT="$(git rev-parse HEAD)"
[[ "$CURRENT" == "$EXPECTED" ]] || { echo "STOP: checkout differs from reviewed PR head"; exit 2; }
[[ -z "$(git status --porcelain -- backend frontend scripts/verify_kite_token_feature.sh)" ]] || {
  echo "STOP: local source is modified; tests would not certify commit $EXPECTED"; exit 2;
}
FREE_KIB="$(df -Pk "$REPO" | awk 'NR==2 {print $4}')"
(( FREE_KIB >= 2097152 )) || { echo "STOP: less than 2 GiB disk free"; exit 2; }
[[ -x backend/.venv/bin/python ]] || { echo "STOP: backend venv missing"; exit 2; }
[[ -d frontend/node_modules ]] || { echo "STOP: frontend dependencies missing"; exit 2; }
echo "===== BACKEND TESTS (MOCKED BROKER; NO REAL ORDERS) ====="
(cd backend && .venv/bin/python -m pytest -q tests/test_kite_token_reveal_mfa.py)
echo "===== FRONTEND TESTS ====="
(cd frontend && npm test -- --run \
  src/components/kite/__tests__/KiteAccessTokenPanel.test.tsx \
  src/components/kite/__tests__/KiteSessionGuardCard.test.tsx)
echo "===== TYPESCRIPT AND BUILD ====="
(cd frontend && npm run build)
echo "SOURCE_TESTS_PASSED=$EXPECTED"
echo "NOT_DEPLOYED=1"
echo "BROKER_FLATNESS_NOT_VERIFIED=1"
echo "LIVE_TOKEN_REVEAL_NOT_VERIFIED=1"
