#!/usr/bin/env bash
# Frozen Apex QA helper. Read-only production checkout; no deployment.
set -Eeuo pipefail
umask 077
ROOT="/run/media/nageshmadaram/STERLING-CARD/Sterling"
if [[ -n "${STERLING_ROOT:-}" ]]; then ROOT="$STERLING_ROOT"; fi
BRANCH="feat/apex-stock-option-scalper"
PIN="f202f382b75a92d51c6c299abcceca5d59b03c61"
MODE="${1:-all}"
fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
case "$MODE" in
  all)
    set +e
    bash "$0" backend
    B=$?
    bash "$0" frontend
    F=$?
    set -e
    printf 'Backend stage: %s\nFrontend stage: %s\n' "$B" "$F"
    (( B == 0 && F == 0 )) || exit 1
    echo "APEX INTEGRATED QA PASSED"
    exit 0 ;;
  backend|frontend) ;;
  *) fail "Usage: bash $0 [all|backend|frontend]" ;;
esac

cd "$ROOT" || fail "Repository unavailable"
command -v unshare >/dev/null || fail "unshare unavailable"
unshare --user --map-root-user --net true || fail "Network isolation unavailable"
git fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
[[ "$(git rev-parse "origin/$BRANCH")" == "$PIN" ]] || fail "Frozen candidate moved"

PY="$ROOT/backend/.venv/bin/python"
MIB=$((1024*1024))
DEPS=0
PATHS=(backend)
SCRATCH=$((64*MIB))
if [[ "$MODE" == backend ]]; then
  [[ -x "$PY" ]] || fail "Python unavailable"
else
  [[ -x "$PY" ]] || fail "Python unavailable for dependency symlink verification"
  [[ -d frontend/node_modules ]] || fail "Frontend dependencies unavailable"
  command -v npm >/dev/null || fail "npm unavailable"
  for p in frontend/package.json frontend/package-lock.json; do
    [[ -f "$p" ]] || fail "Dependency manifest unavailable: $p"
    [[ "$(git hash-object "$p")" == "$(git rev-parse "$PIN:$p")" ]] ||
      fail "Existing dependency manifest differs from candidate: $p"
  done
  APPARENT="$(du -s -B1 --apparent-size frontend/node_modules | awk '{print $1}')"
  ALLOCATED="$(du -s -B1 frontend/node_modules | awk '{print $1}')"
  [[ "$APPARENT" =~ ^[0-9]+$ && "$ALLOCATED" =~ ^[0-9]+$ ]] || fail "Cannot determine dependency size"
  DEPS=$((APPARENT > ALLOCATED ? APPARENT : ALLOCATED))
  PATHS=(backend frontend scripts)
  SCRATCH=$((192*MIB))
fi
# Measure the exact candidate archive without writing it to disk. Include
# allowance for filesystem allocation and transient test/build output.
SOURCE="$(git archive "$PIN" "${PATHS[@]}" | wc -c)"
[[ "$SOURCE" =~ ^[[:space:]]*[0-9]+[[:space:]]*$ ]] || fail "Cannot measure source archive"
SOURCE=$((SOURCE))
SOURCE_ALLOWANCE=$((SOURCE+32*MIB))
SYSTEM_DEVICE="$(stat -c %d /)"
PARENTS=("$ROOT/.." "$HOME")
if [[ -n "${APEX_QA_PARENT:-}" ]]; then PARENTS=("$APEX_QA_PARENT"); fi
PARENT=""
for candidate in "${PARENTS[@]}"; do
  [[ -d "$candidate" && -w "$candidate" && -x "$candidate" ]] || continue
  candidate="$(realpath -e "$candidate")"
  FREE="$(df -PB1 "$candidate" | awk 'NR==2 {print $4}')"
  [[ "$FREE" =~ ^[0-9]+$ ]] || continue
  RESERVE=$((256*MIB))
  if [[ "$(stat -c %d "$candidate")" == "$SYSTEM_DEVICE" ]]; then
    RESERVE=$((1024*MIB))
  fi
  NEEDED=$((SOURCE_ALLOWANCE+DEPS+SCRATCH+RESERVE))
  printf 'Storage: %s | free=%s required=%s source=%s dependencies=%s scratch=%s reserve=%s bytes\n' \
    "$candidate" "$FREE" "$NEEDED" "$SOURCE" "$DEPS" "$SCRATCH" "$RESERVE"
  if (( FREE >= NEEDED )); then PARENT="$candidate"; break; fi
done
[[ -n "$PARENT" ]] || fail "No eligible QA volume has sufficient space; set APEX_QA_PARENT to an existing writable volume"

QA="$(mktemp -d "$PARENT/apex-$MODE-qa.XXXXXX")"
WORK="$QA/work"
cleanup() {
  rc=$?
  trap - EXIT
  # Remove only the scratch subtree created by this invocation. Never
  # remove earlier QA directories, production files or captured evidence.
  if [[ -d "$WORK" && ! -L "$WORK" && "$WORK" == "$QA/work" ]]; then
    cd "$QA"
    if ! rm -rf --one-file-system -- "$WORK"; then
      printf 'WARNING: scratch cleanup incomplete: %s\n' "$WORK" >&2
      if (( rc == 0 )); then rc=2; fi
    fi
  fi
  printf '\nStage: %s\nEvidence: %s\nExit: %s\n' "$MODE" "$QA" "$rc"
  exit "$rc"
}
trap cleanup EXIT
mkdir -p "$WORK/home" "$WORK/tmp"
printf 'Commit: %s\nStage: %s\nEvidence: %s\n' "$PIN" "$MODE" "$QA"
if [[ "$MODE" == backend ]]; then
  git archive "$PIN" backend | tar -x -C "$WORK"
  cd "$WORK/backend"
  set +e
  unshare --user --map-root-user --net env -i \
    PATH=/usr/bin:/bin HOME="$WORK/home" TMPDIR="$WORK/tmp" \
    PYTHONPATH="$WORK/backend" PYTHONDONTWRITEBYTECODE=1 \
    STERLING_UNDER_TEST=1 "$PY" -m pytest tests/test_apex_*.py \
    -q --tb=short 2>&1 | tee "$QA/result.log"
  STATUS=("${PIPESTATUS[@]}")
  set -e
else
  git archive "$PIN" backend frontend scripts | tar -x -C "$WORK"
  cp -a --reflink=auto "$ROOT/frontend/node_modules" "$WORK/frontend/node_modules"
  "$PY" - "$WORK/frontend/node_modules" <<'PYTHON'
from pathlib import Path
import sys
base = Path(sys.argv[1]).resolve()
for link in base.rglob("*"):
    if link.is_symlink() and not link.resolve().is_relative_to(base):
        raise SystemExit(f"BLOCKED: dependency symlink leaves isolated tree: {link}")
print("Dependency symlink isolation verified")
PYTHON
  cd "$WORK/frontend"
  set +e
  unshare --user --map-root-user --net env -i \
    PATH="$PATH" HOME="$WORK/home" TMPDIR="$WORK/tmp" CI=true \
    npm run build 2>&1 | tee "$QA/result.log"
  STATUS=("${PIPESTATUS[@]}")
  set -e
fi
printf 'Commit: %s\nStage: %s\nProcess exit: %s\nLog exit: %s\n' \
  "$PIN" "$MODE" "${STATUS[0]}" "${STATUS[1]}" | tee "$QA/summary.txt"
(cd "$QA" && sha256sum result.log summary.txt > evidence.sha256)
(( STATUS[0] == 0 && STATUS[1] == 0 )) || exit 1
echo "APEX $MODE QA PASSED"
