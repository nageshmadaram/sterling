#!/usr/bin/env bash
# Reproduce the two standalone witness suites from immutable Git blobs.
# Deliberately excludes application package initialization and repository conftest.
set -Eeuo pipefail
umask 077
fail() { echo "BLOCKED: $*" >&2; exit 2; }
[[ $# == 3 ]] || fail "Usage: bash verify_witness_modules.sh REPO_ROOT FULL_COMMIT_SHA ABSOLUTE_PYTHON"
ROOT="$(realpath "$1")"
PIN="$2"
PY="$3"
[[ "$PIN" =~ ^[a-f0-9]{40}$ ]] || fail "Full immutable commit SHA required"
[[ "$PY" == /* && -x "$PY" ]] || fail "Absolute executable Python required"
[[ "$(git -C "$ROOT" rev-parse --show-toplevel)" == "$ROOT" ]] || fail "Not a repository root"
REMOTE="$(git -C "$ROOT" remote get-url origin)"
case "$REMOTE" in
  https://github.com/nageshmadaram/sterling|https://github.com/nageshmadaram/sterling.git|git@github.com:nageshmadaram/sterling.git|ssh://git@github.com/nageshmadaram/sterling.git) ;;
  *) fail "Unexpected repository remote" ;;
esac
[[ "$(git -C "$ROOT" rev-parse "$PIN^{commit}")" == "$PIN" ]] || fail "Candidate not fetched"
QA="$(mktemp -d "${TMPDIR:-/tmp}/sterling-witness-qa.XXXXXXXX")"
QA="$(realpath "$QA")"
mkdir -p "$QA/app/services/kite_engine" "$QA/home" "$QA/tmp" "$QA/cache"
touch "$QA/app/__init__.py" "$QA/app/services/__init__.py" "$QA/app/services/kite_engine/__init__.py"
echo "QA_DIR=$QA"
echo "candidate=$PIN" > "$QA/result.txt"
extract() {
  local source="$1" target="$2" expected actual mode
  expected="$(git -C "$ROOT" rev-parse "$PIN:$source")"
  mode="$(git -C "$ROOT" ls-tree "$PIN" -- "$source" | awk '{print $1}')"
  [[ "$mode" == 100644 || "$mode" == 100755 ]] || fail "Unexpected Git mode for $source"
  git -C "$ROOT" show "$PIN:$source" > "$QA/$target"
  actual="$(git hash-object --no-filters "$QA/$target")"
  [[ "$actual" == "$expected" ]] || fail "Blob mismatch: $source"
  printf 'blob=%s %s\n' "$actual" "$source" >> "$QA/result.txt"
}
extract backend/app/services/storage_fault_witness.py app/services/storage_fault_witness.py
extract backend/app/services/kite_engine/drawdown_witness.py app/services/kite_engine/drawdown_witness.py
extract backend/tests/unit/test_storage_fault_witness.py test_storage_fault_witness.py
extract backend/tests/services/test_drawdown_witness.py test_drawdown_witness.py
cd "$QA"
clean_env=(env -i "PATH=/usr/bin:/bin" "HOME=$QA/home" "TMPDIR=$QA/tmp" "XDG_CACHE_HOME=$QA/cache"
  "LANG=C.UTF-8" "PYTHONDONTWRITEBYTECODE=1" "PYTHONNOUSERSITE=1" "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1")
"${clean_env[@]}" "$PY" -c 'import sys,sqlite3,pytest,platform; print(sys.version); print("pytest",pytest.__version__); print("SQLite",sqlite3.sqlite_version); print(platform.system(),platform.machine())' | tee -a "$QA/result.txt"
code=0
"${clean_env[@]}" "$PY" -m pytest -c /dev/null -q test_storage_fault_witness.py test_drawdown_witness.py > "$QA/pytest.log" 2>&1 || code=$?
cat "$QA/pytest.log"
printf 'pytest_exit=%s\n' "$code" | tee -a "$QA/result.txt"
sha256sum "$QA/result.txt" "$QA/pytest.log" > "$QA/SHA256SUMS"
echo "Evidence: $QA"
echo "Scope: standalone witness modules only; no application, broker, deployment, or production acceptance."
exit "$code"
