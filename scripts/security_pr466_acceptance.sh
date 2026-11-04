#!/usr/bin/env bash
# Read-only acceptance of PR #466 against an isolated Git worktree.
# Does not merge, publish, restart services, or load broker credentials.
set -Eeuo pipefail
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
BRANCH="fix/security-audit-error-redaction-proxy-20261103"
REF="refs/remotes/origin/$BRANCH"
PYTHON="$ROOT/backend/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "BLOCKED: installed backend/.venv Python required" >&2
  exit 2
fi
free_kib="$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')"
if [[ ! "$free_kib" =~ ^[0-9]+$ ]] || (( free_kib < 3145728 )); then
  echo "BLOCKED: at least 3 GiB free disk needed; no worktree created" >&2
  exit 2
fi

git fetch --no-tags origin "refs/heads/$BRANCH:$REF"
sha="$(git rev-parse --verify "$REF^{commit}")"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "Invalid PR SHA" >&2; exit 2; }

QA="$(mktemp -d "$ROOT-security-qa-XXXXXXXX")"
cleanup() {
  git -C "$ROOT" worktree remove --force "$QA" >/dev/null 2>&1 || true
  rmdir "$QA" >/dev/null 2>&1 || true
}
trap cleanup EXIT

git worktree add --detach "$QA" "$sha"
mkdir -p "$QA/.qa-state"
echo "Security PR acceptance: ${sha}"
echo "Original checkout and its running broker backend remain unchanged."

# Explicitly keep the entire production environment outside tests.
# The temporary HOME and DB isolate tests from broker keys, the operator profile,
# and existing Sterling state. No network-backed broker credentials are passed.
TEST_ENV=(
  env -i
  PATH="$PATH"
  HOME="$QA"
  TMPDIR="$QA/.qa-state"
  PYTHONDONTWRITEBYTECODE=1
  PYTHONPATH="$QA/backend:$QA"
  ENVIRONMENT=test
  STERLING_DB_PATH="$QA/.qa-state/unit-test.db"
  STERLING_OWNER_UID=qa-only
)

cd "$QA/backend"
"${TEST_ENV[@]}" "$PYTHON" -m compileall -q app/api/v1/endpoints app/core
"${TEST_ENV[@]}" "$PYTHON" -m pytest -q --tb=short   tests/unit/test_api_error_redaction.py   tests/unit/test_global_operator_authorization.py   tests/unit/test_auth_endpoint_hardening.py   tests/unit/test_route_auth_coverage.py

if [[ "${1:-focused}" == "--full" ]]; then
  "${TEST_ENV[@]}" "$PYTHON" -m pytest -q --tb=short tests/unit
else
  echo "FOCUSED ONLY: run with --full for the full backend unit-test suite."
fi
echo "ACCEPTANCE PASS ${sha}; no merge, restart, or deployment performed."
