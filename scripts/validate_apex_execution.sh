#!/usr/bin/env bash
# Targeted exact-commit validation only. Never deploy, restart or access live state.
set -Eeuo pipefail
umask 077
ROOT="$(realpath "$HOME/Sterling")"
MEDIA="$(dirname "$ROOT")"
TARGET="${1:?exact candidate commit required}"
PY="$ROOT/backend/.venv/bin/python"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]]
mountpoint -q "$MEDIA"
test -x "$PY"
cd -P "$ROOT"
git cat-file -e "$TARGET^{commit}"
git merge-base --is-ancestor be7504320753c646eac4f73004ea43608353e1ef "$TARGET"
git diff --check be7504320753c646eac4f73004ea43608353e1ef "$TARGET"
STAGE="$(mktemp -d "$MEDIA/apex-execution-test.XXXXXXXX")"
trap 'rm -rf -- "$STAGE"' EXIT
mkdir -p "$STAGE"/{source,home,tmp,state}
git archive "$TARGET" | tar -xf - -C "$STAGE/source"
test ! -e "$STAGE/source/backend/.env"
test ! -L "$STAGE/source/backend/.env"
cd "$STAGE/source/backend"
env -i HOME="$STAGE/home" PATH="$PATH" LANG=C.UTF-8 TMPDIR="$STAGE/tmp" \
  PYTHONPATH="$STAGE/source/backend:$STAGE/source" PYTHONDONTWRITEBYTECODE=1 \
  STERLING_ROOT="$STAGE/source" STERLING_STATE_ROOT="$STAGE/state" \
  STERLING_LIVE_EXECUTION=0 STERLING_APEX_ADAPTIVE_PREVIEW=0 \
  timeout -k 10s 240s "$PY" -m pytest -q \
  tests/test_apex_execution_admission.py tests/test_apex_execution_lifecycle.py \
  tests/test_apex_live_adaptive.py tests/test_apex_execution_coordinator.py \
  tests/test_apex_execution_worker.py tests/test_apex_execution_journal_integration.py \
  tests/test_apex_automatic_dispatch.py tests/unit/test_release_entry_authority.py
echo "APEX_TARGETED_TESTS_PASSED=$TARGET"
echo "NO_DEPLOYMENT_OR_LIVE_ACTIVATION"
