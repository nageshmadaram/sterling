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
BASE="$(realpath "$BASE")"
if [[ "${STERLING_QA_REUSE:-0}" == 1 ]]; then
  matches=()
  while IFS= read -r -d '' entry; do
    [[ "$entry" == "worktree "* ]] || continue
    candidate="${entry#worktree }"
    [[ "$candidate" == "$BASE"/sterling-arc-qa.*/checkout ]] || continue
    [[ -d "$candidate" && ! -L "$candidate" ]] || continue
    [[ "$(git -C "$candidate" rev-parse HEAD)" == "$PIN" ]] || continue
    matches+=("$candidate")
  done < <(git -C "$ROOT" worktree list --porcelain -z)
  [[ "${#matches[@]}" == 1 ]] || fail "Expected exactly one QA worktree for this pin; do not reuse ambiguous evidence"
  WT="${matches[0]}"
  QA="$(dirname "$WT")"
  [[ ! -L "$QA" && "$(realpath "$WT")" == "$WT" && "$WT" != "$ROOT" ]] || fail "Unsafe reuse path"
  [[ -z "$(git -C "$WT" status --porcelain --untracked-files=all)" ]] || fail "Existing QA checkout is not pristine; preserve it and run without STERLING_QA_REUSE"
  [[ ! -e "$QA/logs/result.txt" && ! -L "$QA/logs/result.txt" ]] || fail "Existing QA evidence must not be overwritten"
  [[ ! -e "$QA/quarantine" && ! -L "$QA/quarantine" ]] || fail "Existing QA quarantine must not be overwritten"
  [[ ! -e "$WT/frontend/node_modules" && ! -L "$WT/frontend/node_modules" ]] || fail "Existing dependencies must not be overwritten"
else
  QA="$(mktemp -d "$BASE/sterling-arc-qa.XXXXXXXX")"
  WT="$QA/checkout"
  git -C "$ROOT" worktree add --detach "$WT" "$PIN"
fi
[[ "$(git -C "$WT" rev-parse HEAD)" == "$PIN" ]] || fail "Unexpected QA checkout"
for dir in "$QA" "$QA/home" "$QA/tmp" "$QA/cache" "$QA/logs" "$QA/quarantine" "$WT" "$WT/backend" "$WT/frontend"; do
  [[ ! -L "$dir" ]] || fail "Unexpected QA directory symlink"
  [[ ! -e "$dir" || -d "$dir" ]] || fail "Unexpected QA directory type"
done
mkdir -p "$QA/home" "$QA/tmp" "$QA/cache" "$QA/logs" "$QA/quarantine"
chmod 700 "$QA" "$QA/home" "$QA/tmp" "$QA/cache" "$QA/logs" "$QA/quarantine"
echo "QA_DIR=$QA"
echo "CANDIDATE=$PIN"
# Quarantine only entries in this detached checkout; never read their contents.
# Check dangling symlinks too. Templates are retained for fixture documentation.
shopt -s nullglob
for dir in "$WT" "$WT/backend" "$WT/frontend"; do
  for path in "$dir"/.env "$dir"/.env.* "$dir"/.envrc; do
    [[ -e "$path" || -L "$path" ]] || continue
    case "$path" in
      *.example|*.sample|*.template|*.dist) [[ ! -L "$path" ]] || fail "Unexpected dotenv template symlink"; continue ;;
    esac
    [[ -f "$path" || -L "$path" ]] || fail "Unexpected dotenv entry"
    relative="${path#"$WT"/}"
    destination="$QA/quarantine/$relative"
    mkdir -p "$(dirname "$destination")"
    [[ ! -e "$destination" && ! -L "$destination" ]] || fail "Quarantine destination exists"
    mv -- "$path" "$destination"
    echo "ISOLATED: $relative"
  done
done
shopt -u nullglob
mkdir -p "$WT/frontend/node_modules"
cp -a --reflink=auto "$ROOT/frontend/node_modules/." "$WT/frontend/node_modules/"

clean_env=(env -i "PATH=$PATH" "HOME=$QA/home" "TMPDIR=$QA/tmp"
  "XDG_CACHE_HOME=$QA/cache" "CI=1" "LANG=C.UTF-8" "PYTHONDONTWRITEBYTECODE=1"
  "PYTHONNOUSERSITE=1")
# Do not force production live settings into pytest: its own hermetic conftest
# enables synthetic live-shaped fixtures and uses a disposable database.
# No inherited credentials or runtime dotenv are supplied to either suite.
(
  cd "$WT/backend" || exit 2
  "${clean_env[@]}" "$PY" -c '
import importlib.util
from pathlib import Path
spec = importlib.util.find_spec("app")
root = (Path.cwd() / "app").resolve()
assert spec and spec.origin and Path(spec.origin).resolve().is_relative_to(root), "Backend import outside QA checkout"
print("Backend import isolation: PASS")
'
) || fail "Backend import isolation failed"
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
  cd "$WT/backend" || exit 2
  run backend_syntax "${clean_env[@]}" "$PY" -m compileall -q app tests
  run backend_regression "${clean_env[@]}" "$PY" -m pytest -q
  exit "$failed"
) || failed=1
(
  cd "$WT/frontend" || exit 2
  run frontend_regression "${clean_env[@]}" npm test -- --run
  run frontend_build "${clean_env[@]}" npm run build
  exit "$failed"
) || failed=1
printf 'aggregate_exit=%s\n' "$failed" | tee -a "$QA/logs/result.txt"
sha256sum "$QA"/logs/*.log "$QA/logs/result.txt" > "$QA/logs/SHA256SUMS"
echo "Evidence: $QA/logs"
echo "QA worktree retained for diagnosis; no production deployment performed."
exit "$failed"
