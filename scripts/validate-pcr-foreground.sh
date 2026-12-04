#!/usr/bin/env bash
# Run only inside the existing isolated PCR SD development worktree.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0
TARGET="${1:?Pass the reviewed target SHA}"
BASE="6fb1e4b8948e679b5d4917d22e5f8639d8e14c61"
BRANCH="integration/pcr-intelligence-20261203"
MOUNT="/run/media/$USER/3331-6535/SterlingHQ/Development"
DEV="$MOUNT/PCR"
ROOT="$(realpath "$HOME/Sterling")"
PY="$ROOT/backend/.venv/bin/python"
mountpoint -q "$MOUNT"
WORK="$(realpath "$(cat "$DEV/current-worktree")")"
case "$WORK" in "$DEV/worktrees/"*) ;; *) echo "BLOCKED: Incorrect workspace"; exit 2;; esac
test "$(stat -c %d "$WORK")" = "$(stat -c %d "$MOUNT")"
test "$(stat -c %d "$WORK")" != "$(stat -c %d "$ROOT")"
test "$(stat -c %d "$WORK")" != "$(stat -c %d "$HOME")"
test "$(stat -c %d "$(realpath "$WORK/frontend/node_modules")")" = "$(stat -c %d "$MOUNT")"
test -z "$(git -C "$WORK" status --porcelain)"
test ! -e "$WORK/backend/.env"
test ! -e "$WORK/frontend/.env.local"
FREE="$(df -PB1 "$DEV" | awk 'NR==2 {print $4}')"
(( FREE > 8*1024*1024*1024 ))
test "$(git -C "$WORK" rev-parse "origin/$BRANCH")" = "$TARGET"
case "$(git -C "$WORK" rev-parse HEAD)" in "$BASE"|"4024d9c7cd84282dbd265e224b9a7042ef1ce634"|"$TARGET") ;; *) echo "BLOCKED: Unexpected revision"; exit 2;; esac
git -C "$WORK" merge-base --is-ancestor "$BASE" "$TARGET"
git -C "$WORK" switch --detach "$TARGET"
EVIDENCE="$(mktemp -d "$DEV/evidence/pcr-foreground-XXXXXXXX")"
mkdir -p "$EVIDENCE"/{home,tmp,cache,config,data,state}
touch "$EVIDENCE/config/"{user,global}.npmrc
echo "EVIDENCE=$EVIDENCE"
clean_env() {
    env -i PATH="$PATH" HOME="$EVIDENCE/home" TMPDIR="$EVIDENCE/tmp" TMP="$EVIDENCE/tmp" TEMP="$EVIDENCE/tmp" \
      XDG_CACHE_HOME="$EVIDENCE/cache" XDG_CONFIG_HOME="$EVIDENCE/config" XDG_DATA_HOME="$EVIDENCE/data" XDG_STATE_HOME="$EVIDENCE/state" \
      npm_config_cache="$EVIDENCE/cache/npm" npm_config_userconfig="$EVIDENCE/config/user.npmrc" npm_config_globalconfig="$EVIDENCE/config/global.npmrc" \
      LANG=C.UTF-8 TZ=Asia/Kolkata CI=true NO_COLOR=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 STERLING_UNDER_TEST=1 "$@"
}
cd "$WORK/frontend"
clean_env ./node_modules/.bin/tsc --noEmit 2>&1 | tee "$EVIDENCE/typescript.log"
clean_env npm run test -- --run --maxWorkers=2 src/features/options-intelligence 2>&1 | tee "$EVIDENCE/frontend.log"
cd "$WORK/backend"
clean_env "$PY" -B -m pytest -q --tb=short --disable-warnings --basetemp="$EVIDENCE/tmp/pytest" --junitxml="$EVIDENCE/backend.xml" \
    tests/test_research_workspace.py tests/unit/test_pcr_*.py 2>&1 | tee "$EVIDENCE/backend.log"
test "$(git -C "$WORK" rev-parse HEAD)" = "$TARGET"
test -z "$(git -C "$WORK" status --porcelain)"
echo "TARGET=$TARGET"
echo "EVIDENCE=$EVIDENCE"
echo "PCR FOREGROUND MONITOR TARGETED VALIDATION: PASS"
echo "No deployment performed."
