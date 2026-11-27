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
NEEDED=$((1024*1024*1024))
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
  DEPS="$(du -s -B1 --apparent-size frontend/node_modules | awk '{print $1}')"
  [[ "$DEPS" =~ ^[0-9]+$ ]] || fail "Cannot determine dependency size"
  NEEDED=$((DEPS+3*1024*1024*1024))
fi
FREE="$(df -PB1 "$ROOT/.." | awk 'NR==2 {print $4}')"
[[ "$FREE" =~ ^[0-9]+$ ]] || fail "Cannot determine storage"
(( FREE >= NEEDED )) || fail "Stage $MODE needs $NEEDED bytes; available $FREE"

QA="$(mktemp -d "$ROOT/../apex-$MODE-qa.XXXXXX")"
trap 'rc=$?; printf "\nStage: %s\nEvidence: %s\nExit: %s\n" "$MODE" "$QA" "$rc"' EXIT
mkdir -p "$QA/home" "$QA/tmp"
printf 'Commit: %s\nStage: %s\nEvidence: %s\n' "$PIN" "$MODE" "$QA"
if [[ "$MODE" == backend ]]; then
  git archive "$PIN" backend | tar -x -C "$QA"
  cd "$QA/backend"
  set +e
  unshare --user --map-root-user --net env -i \
    PATH=/usr/bin:/bin HOME="$QA/home" TMPDIR="$QA/tmp" \
    PYTHONPATH="$QA/backend" PYTHONDONTWRITEBYTECODE=1 \
    STERLING_UNDER_TEST=1 "$PY" -m pytest tests/test_apex_*.py \
    -q --tb=short 2>&1 | tee "$QA/result.log"
  STATUS=("${PIPESTATUS[@]}")
  set -e
else
  git archive "$PIN" backend frontend scripts | tar -x -C "$QA"
  cp -a --reflink=auto "$ROOT/frontend/node_modules" "$QA/frontend/node_modules"
  "$PY" - "$QA/frontend/node_modules" <<'PYTHON'
from pathlib import Path
import sys
base = Path(sys.argv[1]).resolve()
for link in base.rglob("*"):
    if link.is_symlink() and not link.resolve().is_relative_to(base):
        raise SystemExit(f"BLOCKED: dependency symlink leaves isolated tree: {link}")
print("Dependency symlink isolation verified")
PYTHON
  cd "$QA/frontend"
  set +e
  unshare --user --map-root-user --net env -i \
    PATH="$PATH" HOME="$QA/home" TMPDIR="$QA/tmp" CI=true \
    npm run build 2>&1 | tee "$QA/result.log"
  STATUS=("${PIPESTATUS[@]}")
  set -e
fi
printf 'Commit: %s\nStage: %s\nProcess exit: %s\nLog exit: %s\n' \
  "$PIN" "$MODE" "${STATUS[0]}" "${STATUS[1]}" | tee "$QA/summary.txt"
(cd "$QA" && sha256sum result.log summary.txt > evidence.sha256)
(( STATUS[0] == 0 && STATUS[1] == 0 )) || exit 1
echo "APEX $MODE QA PASSED"
