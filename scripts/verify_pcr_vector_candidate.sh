#!/usr/bin/env bash
# Validate an exact VECTOR candidate outside the running checkout.
# No deployment, service restart, broker login, or production state changes.
set -Eeuo pipefail
umask 077

die() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
[[ $# == 1 && "$1" =~ ^[0-9a-f]{40}$ ]] || die 'Pass an exact candidate commit SHA.'
TARGET="$1"
ROOT="$(git rev-parse --show-toplevel)"
ROOT="$(realpath "$ROOT")"
git -C "$ROOT" cat-file -e "$TARGET^{commit}" || die 'Candidate is not fetched.'
PY="$ROOT/backend/.venv/bin/python"
[[ -x "$PY" ]] || die 'Backend Python environment missing.'
[[ -d "$ROOT/frontend/node_modules" ]] || die 'Frontend dependencies missing.'
PARENT="$(realpath "${VECTOR_QA_PARENT:-$(dirname "$ROOT")}")"
[[ -w "$PARENT" ]] || die 'Candidate staging location is not writable.'

# Estimate extracted bytes plus an independent dependency copy. Leave 2 GiB
# untouched on the source filesystem. Never link mutable test dependencies
# to production node_modules.
SOURCE_BYTES="$(git -C "$ROOT" ls-tree -rl "$TARGET" -- backend frontend scripts | awk '$2=="blob" && $4~/^[0-9]+$/ {s+=$4} END {printf "%.0f",s+0}')"
DEPS_BYTES="$(du -sb "$ROOT/frontend/node_modules" | awk '{print $1}')"
FREE="$(df -PB1 "$PARENT" | awk 'NR==2{print $4}')"
[[ "$SOURCE_BYTES" =~ ^[0-9]+$ && "$DEPS_BYTES" =~ ^[0-9]+$ && "$FREE" =~ ^[0-9]+$ ]] || die 'Cannot establish staging disk headroom.'
(( FREE > SOURCE_BYTES + DEPS_BYTES + 2*1024*1024*1024 )) || die 'Insufficient space for isolated staging and 2 GiB reserve.'

STAGE="$(mktemp -d "$PARENT/.vector-qa-XXXXXXXX")"
EVIDENCE="$(mktemp -d "$PARENT/vector-qa-evidence-XXXXXXXX")"
trap 'rm -rf -- "$STAGE"' EXIT
printf '%s\n' "$TARGET" > "$EVIDENCE/candidate.txt"
echo "EVIDENCE=$EVIDENCE"
mkdir -p "$STAGE/home" "$STAGE/tmp" "$STAGE/state"
git -C "$ROOT" archive "$TARGET" backend frontend scripts | tar -x -C "$STAGE"
[[ ! -e "$STAGE/backend/.env" && ! -L "$STAGE/backend/.env" ]] || die 'Candidate contains a backend environment file.'
[[ ! -e "$STAGE/frontend/node_modules" && ! -L "$STAGE/frontend/node_modules" ]] || die 'Candidate contains frontend dependencies.'
cp -a --reflink=auto "$ROOT/frontend/node_modules" "$STAGE/frontend/node_modules"


# Tests inherit only synthetic/disposable state; never the service environment.
CLEAN=(env -i "HOME=$STAGE/home" "TMPDIR=$STAGE/tmp" "PATH=$PATH"
  "LANG=C.UTF-8" "PYTHONDONTWRITEBYTECODE=1" "PYTHONNOUSERSITE=1"
  "STERLING_UNDER_TEST=1" "STERLING_ROOT=$STAGE" "STERLING_BUILD_SHA=$TARGET"
  "STERLING_STATE_ROOT=$STAGE/state" "STERLING_DB_PATH=$STAGE/tmp/sterling_test.db"
  "PYTHONPATH=$STAGE/backend" "npm_config_cache=$STAGE/tmp/npm"
  "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1" "CI=1")
run_check() {
  local name="$1" directory="$2" result
  shift 2
  echo "=== $name ==="
  if (cd "$directory" && "${CLEAN[@]}" "$@") 2>&1 | tee "$EVIDENCE/$name.log"; then
    result=PASS
  else
    result=FAIL
  fi
  printf '%s %s\n' "$name" "$result" | tee -a "$EVIDENCE/summary.txt"
  [[ "$result" == PASS ]]
}

# Repair only the disposable stage, using the exact candidate lockfile.
# The production node_modules and package-lock.json are never modified.
frontend_tools_ready() {
  [[ -x "$STAGE/frontend/node_modules/.bin/vitest" &&
     -x "$STAGE/frontend/node_modules/.bin/tsc" &&
     -x "$STAGE/frontend/node_modules/.bin/vite" &&
     -f "$STAGE/frontend/node_modules/@tailwindcss/cli/dist/index.mjs" ]]
}
if ! frontend_tools_ready; then
  echo "=== staged dependency repair (candidate lockfile) ==="
  [[ -f "$STAGE/frontend/package-lock.json" ]] || die 'Candidate lockfile missing.'
  FREE_NOW="$(df -PB1 "$PARENT" | awk 'NR==2{print $4}')"
  [[ "$FREE_NOW" =~ ^[0-9]+$ ]] || die 'Cannot establish repair disk headroom.'
  (( FREE_NOW > DEPS_BYTES + 2*1024*1024*1024 )) || die 'Insufficient staging headroom for lockfile repair.'
  run_check dependencies "$STAGE/frontend" npm ci --include=dev --no-audit --no-fund --prefer-offline ||
    die 'Isolated lockfile dependency repair failed; see dependency log.'
  frontend_tools_ready || die 'Required frontend tools missing after isolated npm ci.'
fi

failed=0
shopt -s nullglob
tests=(
    "$STAGE"/backend/tests/test_vector_*.py
    "$STAGE"/backend/tests/test_apex_*.py
    "$STAGE"/backend/tests/unit/test_pcr_*.py
    "$STAGE"/backend/tests/test_research_workspace.py
    "$STAGE"/backend/tests/test_kite_option_chain_research_exchange.py
    "$STAGE"/backend/tests/test_kite_ticker.py
    "$STAGE"/backend/tests/test_kite_ticker_subscription_safety.py
    "$STAGE"/backend/tests/e2e_live/test_admission_dry_run.py
)
(( ${#tests[@]} > 0 )) || die 'No VECTOR/APEX backend tests found.'
run_check backend "$STAGE/backend" "$PY" -m pytest -q "${tests[@]}" || failed=1
run_check recovery "$STAGE/backend" "$PY" -m pytest -q tests/unit/test_backup_coverage.py tests/unit/test_full_backup_contents.py tests/unit/test_recovery_store.py tests/unit/test_state_paths.py tests/unit/test_snapback_recovery_coverage.py || failed=1
run_check frontend "$STAGE/frontend" ./node_modules/.bin/vitest run src/components/kite/board/__tests__/ApexBoard.access.test.tsx src/components/kite/board/__tests__/VectorSignalCard.test.tsx src/hooks/__tests__/brokerAccountQueryReset.test.ts src/features/options-intelligence src/components/kite/board/__tests__/ApexAdaptivePreview.test.tsx || failed=1
run_check typescript "$STAGE/frontend" ./node_modules/.bin/tsc --noEmit || failed=1
run_check build "$STAGE/frontend" npm run build || failed=1
echo "=== CANDIDATE SUMMARY ==="
cat "$EVIDENCE/summary.txt"
echo "EVIDENCE=$EVIDENCE"
exit "$failed"
