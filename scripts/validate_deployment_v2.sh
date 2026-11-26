#!/usr/bin/env bash
# Validate PR #740 without modifying production services.
set -Eeuo pipefail
cd "$(git rev-parse --show-toplevel)"
ROOT="$PWD"
test "$#" -eq 1 || { echo 'Provide exact PR head SHA' >&2; exit 2; }
TARGET="$1"
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] || { echo 'Require exact 40-character commit' >&2; exit 2; }
command -v node >/dev/null && command -v npm >/dev/null || {
  echo 'Node.js/npm unavailable; nothing executed' >&2; exit 2;
}
[[ "$(git rev-parse --verify "$TARGET^{commit}")" == "$TARGET" ]] || {
  echo 'Expected commit missing; fetch feature branch first' >&2; exit 2;
}
FREE=$(df -Pk . | awk 'NR==2{print $4}')
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 5242880 )) || {
  echo 'At least 5 GiB of free disk required for isolated build' >&2; exit 2;
}
echo "VALIDATING_PR_HEAD=$TARGET"
echo 'VALIDATION_SCOPE=isolated; no backend, web service or broker changes'
TMP="$(mktemp -d /tmp/sterling-pr740-check-XXXXXXXX)"
WORKTREE="$TMP/source"
cleanup(){
  git worktree remove --force -- "$WORKTREE" >/dev/null 2>&1 || true
  rm -rf -- "$TMP"
}
trap cleanup EXIT
git worktree add --detach "$WORKTREE" "$TARGET"
(
  cd "$WORKTREE"
  echo '=== Python syntax and offline release tests ==='
  python3 -m py_compile scripts/sterling_release.py
  python3 -m unittest discover -s scripts/tests -p test_sterling_release_v2.py -v
  echo '=== Clean frontend installation ==='
  cd frontend
  export npm_config_cache="$TMP/npm-cache"
  npm ci --no-audit --no-fund
  echo '=== TypeScript and production Vite build ==='
  npm run build
  echo '=== PR report and release planner regressions ==='
  npx vitest run \
    src/components/kite/__tests__/deploymentPlanner.test.ts \
    src/components/kite/__tests__/PullRequestReportPane.test.tsx \
    src/components/kite/__tests__/DeliveryFlowView.test.tsx
)
echo "SOURCE_TESTS_PASS=$TARGET"
echo 'Host browser acceptance and independent review remain separate.'
