#!/usr/bin/env bash
# Run the consolidated candidate's tests/build in an isolated detached worktree.
# No deployment, merge, live credentials, production DB or production checkout edits.
set -Eeuo pipefail
umask 077

fail() { echo "BLOCKED: $*" >&2; exit 2; }
[[ $# == 2 ]] || fail "Usage: bash verify_arc_candidate.sh REPO_ROOT FULL_COMMIT_SHA"
ROOT="$(realpath "$1")"
PIN="$2"
[[ "$PIN" =~ ^[a-f0-9]{40}$ ]] || fail "Full immutable commit SHA required"
[[ "$(git -C "$ROOT" rev-parse --show-toplevel)" == "$ROOT" ]] || fail "Not a repository root"
REMOTE="$(git -C "$ROOT" remote get-url origin)"
case "$REMOTE" in
  https://github.com/nageshmadaram/sterling|https://github.com/nageshmadaram/sterling.git|git@github.com:nageshmadaram/sterling.git|ssh://git@github.com/nageshmadaram/sterling.git) ;;
  *) fail "Unexpected repository remote" ;;
esac
[[ "$(git -C "$ROOT" rev-parse "$PIN^{commit}")" == "$PIN" ]] || fail "Candidate not fetched"
PY="$ROOT/backend/.venv/bin/python"
[[ -x "$PY" ]] || fail "Existing backend test environment unavailable: $PY"
[[ -d "$ROOT/frontend/node_modules" ]] || fail "Existing frontend dependencies unavailable"
cmp -s <(git -C "$ROOT" show "$PIN:frontend/package-lock.json") "$ROOT/frontend/package-lock.json" ||
  fail "Frontend lockfile differs; install candidate dependencies in a separate QA environment"
BASE="${STERLING_QA_BASE:-$(dirname "$ROOT")}"
[[ -d "$BASE" ]] || fail "QA destination missing"
need="$(du -sb "$ROOT/frontend/node_modules" | awk '{print $1}')"
free="$(df -PB1 "$BASE" | awk 'NR==2{print $4}')"
[[ "$need" =~ ^[0-9]+$ && "$free" =~ ^[0-9]+$ ]] || fail "Cannot establish disk space"
(( free > need + 2147483648 )) || fail "Insufficient free space for isolated frontend dependencies and worktree"
QA="$(mktemp -d "$BASE/sterling-arc-qa.XXXXXXXX")"
WT="$QA/checkout"
mkdir -p "$QA/home" "$QA/tmp" "$QA/cache" "$QA/logs"
git -C "$ROOT" worktree add --detach "$WT" "$PIN"
[[ "$(git -C "$WT" rev-parse HEAD)" == "$PIN" ]] || fail "Unexpected QA checkout"
for path in "$WT/.env" "$WT/backend/.env" "$WT/frontend/.env"; do
  [[ ! -e "$path" ]] || fail "Candidate contains a runtime dotenv file; refuse QA"
done
mkdir -p "$WT/frontend/node_modules"
cp -a --reflink=auto "$ROOT/frontend/node_modules/." "$WT/frontend/node_modules/"

clean_env=(env -i "PATH=$PATH" "HOME=$QA/home" "TMPDIR=$QA/tmp"
  "XDG_CACHE_HOME=$QA/cache" "CI=1" "LANG=C.UTF-8" "PYTHONDONTWRITEBYTECODE=1")
echo "QA_DIR=$QA"
echo "CANDIDATE=$PIN"
printf 'candidate=%s\n' "$PIN" > "$QA/logs/result.txt"
failed=0
run() {
  local name="$1"; shift
  local code
  if "$@" >"$QA/logs/$name.log" 2>&1; then
    code=0
  else
    code=$?
    failed=1
  fi
  printf '%s=%s\n' "$name" "$code" | tee -a "$QA/logs/result.txt"
  tail -n 25 "$QA/logs/$name.log"
}
(
  cd "$WT/backend"
  run backend_syntax "${clean_env[@]}" "$PY" -m compileall -q app tests
  run backend_regression "${clean_env[@]}" "$PY" -m pytest -q
  exit "$failed"
) || failed=1
(
  cd "$WT/frontend"
  run frontend_regression "${clean_env[@]}" npm test -- --run
  run frontend_build "${clean_env[@]}" npm run build
  exit "$failed"
) || failed=1
printf 'aggregate_exit=%s\n' "$failed" | tee -a "$QA/logs/result.txt"
sha256sum "$QA"/logs/*.log "$QA/logs/result.txt" > "$QA/logs/SHA256SUMS"
echo "Evidence: $QA/logs"
echo "QA worktree retained for diagnosis; no production deployment performed."
exit "$failed"
