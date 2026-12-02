#!/usr/bin/env bash
# Read-only live evidence inventory + isolated candidate acceptance.
# No service restart, broker login/order, release pointer or production state write.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0 GIT_TERMINAL_PROMPT=0
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
TARGET="${1:?usage: bash scripts/verify_apex_history_candidate.sh FULL_SHA}"
[[ "$TARGET" =~ ^[a-f0-9]{40}$ ]] && [[ "$(git rev-parse "$TARGET^{commit}")" == "$TARGET" ]] ||
  { echo "BLOCKED: exact candidate commit required" >&2; exit 2; }
BASE="$(git rev-parse HEAD)"
PYTHON="$ROOT/backend/.venv/bin/python"
[[ -x "$PYTHON" ]] || { echo "BLOCKED: existing test interpreter unavailable" >&2; exit 2; }
E="$(mktemp -d "$ROOT/.runtime/maintenance-evidence/apex-history-qa-XXXXXXXX")"
STAGE="$E/source"
echo "EVIDENCE=$E"
echo "CANDIDATE=$TARGET"
trap 'echo "BLOCKED: candidate validation stopped at line $LINENO; evidence=$E" >&2' ERR
trap 'rm -rf -- "$STAGE"' EXIT

echo "=== Read-only production history and coverage inventory ==="
# Execute committed candidate diagnostics against the existing deployment's
# read-only SQLite connections; stdout contains only counts and machine reasons.
git show "$TARGET:scripts/inspect_apex_signal_evidence.py" |
  env STERLING_ROOT="$ROOT" PYTHONPATH="$ROOT/backend:$ROOT" \
      PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
      timeout 45s "$PYTHON" -u - | tee "$E/history-inventory.log"

echo "=== Prepare isolated immutable test source ==="
FREE="$(df -PB1 "$E" | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] && (( FREE >= 3221225472 )) ||
  { echo "BLOCKED: less than 3 GiB free on candidate staging filesystem" >&2; exit 2; }
mkdir -p "$STAGE/home" "$STAGE/tmp" "$STAGE/state"
git archive "$TARGET" backend frontend scripts | tar -xf - -C "$STAGE"
[[ ! -e "$STAGE/backend/.env" && ! -L "$STAGE/backend/.env" ]] ||
  { echo "BLOCKED: unexpected environment file in candidate archive" >&2; exit 2; }

echo "=== Backend API, persistence and account-isolation tests ==="
(
  cd "$STAGE/backend"
  timeout -k 15s 300s env -i \
    HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" \
    PYTHONPATH="$STAGE/backend:$STAGE" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    STERLING_ROOT="$STAGE" STERLING_STATE_ROOT="$STAGE/state" \
    "$PYTHON" -m pytest -q tests/test_apex_live_signals.py tests/test_apex_naming.py
) 2>&1 | tee "$E/backend-tests.log"

echo "=== Isolated frontend dependencies ==="
(
  cd "$STAGE/frontend"
  timeout -k 15s 600s env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 \
    TMPDIR="$STAGE/tmp" npm_config_cache="$HOME/.npm" \
    npm ci --prefer-offline --no-audit --no-fund
) 2>&1 | tee "$E/npm-ci.log"

echo "=== Frontend history and existing board regressions ==="
(
  cd "$STAGE/frontend"
  timeout -k 15s 180s env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 \
    TMPDIR="$STAGE/tmp" ./node_modules/.bin/vitest run \
    src/components/kite/board/__tests__/ApexBoard.access.test.tsx
) 2>&1 | tee "$E/frontend-tests.log"

echo "=== TypeScript ==="
(
  cd "$STAGE/frontend"
  timeout -k 15s 180s env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 \
    TMPDIR="$STAGE/tmp" ./node_modules/.bin/tsc --noEmit
) 2>&1 | tee "$E/typescript.log"

[[ "$(git rev-parse HEAD)" == "$BASE" ]] ||
  { echo "BLOCKED: production checkout changed concurrently" >&2; exit 2; }
printf '%s\n' "$TARGET" > "$E/candidate.txt"
printf 'backend PASS\nfrontend PASS\ntypescript PASS\nproduction_checkout_unchanged PASS\n' > "$E/summary.txt"
echo "APEX HISTORY CANDIDATE ACCEPTANCE: PASS"
echo "EVIDENCE=$E"
echo "No production deployment or trading permission change."
