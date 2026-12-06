#!/usr/bin/env bash
# Run only inside the existing isolated PCR SD development worktree.
set -Eeuo pipefail
umask 077
export GIT_OPTIONAL_LOCKS=0
TARGET="${1:?Pass the reviewed target SHA}"
[[ "$TARGET" =~ ^[0-9a-f]{40}$ ]] || { echo "BLOCKED: Pass an exact lowercase 40-character commit SHA"; exit 2; }
BRANCH="${2:-main}"
case "$BRANCH" in main|engineering/pcr-final-acceptance-20261205|engineering/pcr-completion-20261205|engineering/pcr-scalp-observation-feed-20261206|engineering/pcr-history-window-20261206|engineering/pcr-operational-hardening-20261206) ;; *) echo "BLOCKED: Unsupported PCR validation ref"; exit 2;; esac
MEDIA="${PCR_VALIDATION_MEDIA:-/run/media/$USER/3331-6535}"
MOUNT="$MEDIA/SterlingHQ/Development"
DEV="$MOUNT/PCR"
ROOT="$(realpath "$HOME/Sterling")"
PY="$ROOT/backend/.venv/bin/python"
mountpoint -q "$MEDIA"
test "$(realpath "$MOUNT")" = "$MOUNT"
test "$(stat -c %d "$MOUNT")" = "$(stat -c %d "$MEDIA")"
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
exec 8>"$DEV/maintenance-validation.lock"
flock -n 8 || { echo "BLOCKED: Another PCR validation is running"; exit 2; }
git -C "$WORK" fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH"
test "$(git -C "$WORK" rev-parse "origin/$BRANCH")" = "$TARGET"
CURRENT="$(git -C "$WORK" rev-parse HEAD)"
git -C "$WORK" merge-base --is-ancestor "$CURRENT" "$TARGET" || { echo "BLOCKED: Existing worktree is not an ancestor of target; preserve it and prepare a clean worktree"; exit 2; }
git -C "$WORK" diff --quiet "$CURRENT" "$TARGET" -- frontend/package.json frontend/package-lock.json backend/requirements.txt backend/requirements.lock.txt || { echo "BLOCKED: Dependency manifests changed; provision matching isolated dependencies before validation"; exit 2; }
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
if [[ "$BRANCH" == engineering/pcr-history-window-20261206 || "$BRANCH" == engineering/pcr-operational-hardening-20261206 ]]; then
    clean_env env VITE_API_BASE_URL= STERLING_BUILD_SHA="$TARGET" npm run build 2>&1 | tee "$EVIDENCE/build.log"
fi
cd "$WORK/backend"
clean_env "$PY" -B -m pytest -q --tb=short --disable-warnings --basetemp="$EVIDENCE/tmp/pytest" --junitxml="$EVIDENCE/backend.xml" \
    tests/test_research_workspace.py tests/test_pcr_card_intelligence.py tests/test_pcr_plan_selection.py tests/test_pcr_scalp_observation.py tests/test_pcr_scalp_progress.py tests/unit/test_pcr_*.py 2>&1 | tee "$EVIDENCE/backend.log"
test "$(git -C "$WORK" rev-parse HEAD)" = "$TARGET"
test -z "$(git -C "$WORK" status --porcelain)"
echo "TARGET=$TARGET"
echo "EVIDENCE=$EVIDENCE"
echo "PCR FOREGROUND MONITOR TARGETED VALIDATION: PASS"
echo "No deployment performed."
