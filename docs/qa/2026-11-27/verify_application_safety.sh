#!/usr/bin/env bash
# Targeted application-level safety regression; no frontend dependencies or deployment.
set -Eeuo pipefail
umask 077
fail() { echo "BLOCKED: $*" >&2; exit 2; }
[[ $# == 3 ]] || fail "Usage: bash verify_application_safety.sh REPO_ROOT FULL_COMMIT_SHA ABSOLUTE_PYTHON"
ROOT="$(realpath "$1")"
PIN="$2"
PY="$3"
[[ "$PIN" =~ ^[a-f0-9]{40}$ ]] || fail "Full immutable commit SHA required"
[[ "$PY" == /* && -x "$PY" ]] || fail "Absolute executable Python required"
[[ "$(git -C "$ROOT" rev-parse --show-toplevel)" == "$ROOT" ]] || fail "Not a repository root"
case "$(git -C "$ROOT" remote get-url origin)" in
  https://github.com/nageshmadaram/sterling|https://github.com/nageshmadaram/sterling.git|git@github.com:nageshmadaram/sterling.git|ssh://git@github.com/nageshmadaram/sterling.git) ;;
  *) fail "Unexpected repository remote" ;;
esac
[[ "$(git -C "$ROOT" rev-parse "$PIN^{commit}")" == "$PIN" ]] || fail "Candidate not fetched"
command -v bwrap >/dev/null || fail "bubblewrap required; no unsandboxed fallback"
BASE="$(realpath "${STERLING_QA_BASE:-/tmp}")"
[[ -d "$BASE" ]] || fail "QA base unavailable"
QA="$(mktemp -d "$BASE/sterling-app-safety-qa.XXXXXXXX")"
echo "QA_DIR=$QA"
mkdir -p "$QA/checkout" "$QA/home" "$QA/tmp" "$QA/cache" "$QA/logs"
printf 'candidate=%s\n' "$PIN" > "$QA/logs/result.txt"
# A Git archive is a pinned source snapshot, not a copy of the dirty live tree.
git -C "$ROOT" ls-tree -r -z "$PIN" -- backend scripts/sterling-safe-mode > "$QA/tree.bin"
env -i PATH=/usr/bin:/bin "$PY" -I -S - "$QA/tree.bin" "$BASE" <<'PYTHON'
import os, pathlib, sys
entries = pathlib.Path(sys.argv[1]).read_bytes().split(b"\0")
for entry in filter(None, entries):
    meta, path = entry.split(b"\t", 1)
    mode, kind, sha = meta.split()
    if mode not in (b"100644", b"100755") or kind != b"blob":
        raise SystemExit("BLOCKED: unexpected archive entry type")
    p = pathlib.PurePosixPath(os.fsdecode(path))
    if p.is_absolute() or ".." in p.parts:
        raise SystemExit("BLOCKED: unsafe archive entry")
    if any(part == ".env" or part == ".envrc" or
           (part.startswith(".env.") and not part.endswith((".example", ".sample", ".template", ".dist")))
           for part in p.parts):
        raise SystemExit("BLOCKED: unexpected dotenv entry")
if os.statvfs(sys.argv[2]).f_bavail * os.statvfs(sys.argv[2]).f_frsize < 512 * 1024 * 1024:
    raise SystemExit("BLOCKED: less than 512 MiB free in QA base")
PYTHON
git -C "$ROOT" archive "$PIN" -- backend scripts/sterling-safe-mode | tar -xf - -C "$QA/checkout"
env -i PATH=/usr/bin:/bin "$PY" -I -S - "$QA/tree.bin" "$QA/checkout" <<'PYTHON' | tee -a "$QA/logs/result.txt"
import hashlib, os, pathlib, sys
root = pathlib.Path(sys.argv[2])
expected = {}
for entry in filter(None, pathlib.Path(sys.argv[1]).read_bytes().split(b"\0")):
    meta, name = entry.split(b"\t", 1)
    mode, kind, sha = meta.split()
    expected[os.fsdecode(name)] = sha.decode()
actual = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() or p.is_symlink()}
if actual != set(expected):
    raise SystemExit("BLOCKED: archive inventory differs from Git tree")
for path, sha in expected.items():
    p = root / path
    if p.is_symlink() or not p.is_file():
        raise SystemExit("BLOCKED: unexpected extracted file type")
    data = p.read_bytes()
    digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    if digest != sha:
        raise SystemExit("BLOCKED: archive blob mismatch: " + path)
print("archive_blobs_verified=" + str(len(expected)))
PYTHON
# Host files are read-only; only QA storage is writable. No inherited secrets,
# no network namespace access to broker/Internet, no live service operations.
# This is not a sandbox for malicious repository code (host files remain readable).
sandbox=(bwrap --die-with-parent --new-session --unshare-net --unshare-pid --unshare-ipc
  --ro-bind / / --dev /dev --proc /proc --bind "$QA" "$QA"
  --chdir "$QA/checkout/backend" --clearenv --setenv PATH /usr/bin:/bin
  --setenv HOME "$QA/home" --setenv TMPDIR "$QA/tmp" --setenv XDG_CACHE_HOME "$QA/cache"
  --setenv LANG C.UTF-8 --setenv PYTHONNOUSERSITE 1 --setenv PYTHONDONTWRITEBYTECODE 1
  --setenv STERLING_UNDER_TEST 1)
"${sandbox[@]}" "$PY" -c '
import importlib.util, os, pathlib, socket, sys, pytest
root = pathlib.Path.cwd()
spec = importlib.util.find_spec("app")
assert spec and spec.origin and pathlib.Path(spec.origin).resolve().is_relative_to(root / "app")
assert os.environ["STERLING_UNDER_TEST"] == "1"
assert not any(os.environ.get(k) for k in ("KITE_ACCESS_TOKEN", "KITE_API_KEY", "TELEGRAM_BOT_TOKEN", "STERLING_DB_PATH"))
print("Python", sys.version, "pytest", pytest.__version__)
print("application_import_origin=" + spec.origin)
' | tee -a "$QA/logs/result.txt" || fail "Sandbox or dependency/import preflight failed"
tests=(
  tests/unit/test_db_storage_fail_closed.py
  tests/unit/test_safe_mode_record_integrity.py
  tests/unit/test_safe_mode_cli_recovery.py
  tests/unit/test_live_runtime.py
  tests/services/test_kite_engine_risk_persistence.py
  tests/unit/test_storage_fault_witness.py
  tests/services/test_drawdown_witness.py
)
code=0
"${sandbox[@]}" "$PY" -m pytest -q "${tests[@]}" > "$QA/logs/pytest.log" 2>&1 || code=$?
tail -n 60 "$QA/logs/pytest.log"
printf 'pytest_exit=%s\n' "$code" | tee -a "$QA/logs/result.txt"
sha256sum "$QA/logs/result.txt" "$QA/logs/pytest.log" "$QA/tree.bin" > "$QA/logs/SHA256SUMS"
echo "Evidence: $QA/logs"
echo "Scope: seven named application test files; no deployment or production acceptance."
exit "$code"
