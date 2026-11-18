#!/usr/bin/env bash
# Sterling V3 read-only UI acceptance; NOT a release or deployment script.
# Isolated worktree and dependencies; no backend, tunnel or broker mutations.
set -Eeuo pipefail

readonly REPO="${STERLING_REVIEW_SOURCE:-$HOME/Sterling}"
readonly WORKTREE="${STERLING_V3_WORKTREE:-$HOME/Sterling-v3-review}"
readonly BRANCH="design/sterling-experience-v3-20261118"
readonly TRACKING="refs/remotes/origin/$BRANCH"
# Operator-selected 2 GiB FLOOR, not a prediction or cap on npm/disk usage.
readonly REQUIRED_FREE_KIB=2097152

fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }
space() {
  local target="$1" free
  free=$(df -Pk "$target" | awk 'NR==2{print $4}')
  [[ "$free" =~ ^[0-9]+$ ]] || fail "cannot measure available disk: $target"
  (( free >= REQUIRED_FREE_KIB )) || fail "less than 2 GiB available on $target; preserving the running Sterling services"
}
for command in git node npm; do command -v "$command" >/dev/null 2>&1 || fail "$command unavailable"; done
[[ -d "$REPO" && ! -L "$REPO" ]] || fail 'main repository missing or a symlink'
[[ -d "$(dirname "$WORKTREE")" ]] || fail 'review worktree parent directory missing'
[[ "$(git -C "$REPO" rev-parse --is-inside-work-tree 2>/dev/null)" == true ]] || fail 'not a Git checkout'
space "$REPO"
space "$(dirname "$WORKTREE")"

before=$(git -C "$REPO" rev-parse HEAD)
printf 'Live checkout remains at: %s\n' "$before"
git -C "$REPO" fetch --no-tags origin "refs/heads/$BRANCH:$TRACKING"
review=$(git -C "$REPO" rev-parse "$TRACKING^{commit}")
[[ "$review" =~ ^[a-f0-9]{40}$ ]] || fail 'unverified review commit'

if [[ -e "$WORKTREE" ]]; then
  [[ -d "$WORKTREE" && ! -L "$WORKTREE" ]] || fail 'existing review worktree is not a regular directory'
  [[ "$(git -C "$WORKTREE" rev-parse --show-toplevel 2>/dev/null)" == "$WORKTREE" ]] || fail 'review path is not a worktree root'
  [[ "$(git -C "$WORKTREE" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" == "$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir)" ]] || fail 'review checkout is not attached to the same repository'
  [[ -z "$(git -C "$WORKTREE" status --porcelain --untracked-files=no)" ]] || fail 'review worktree has tracked changes; will not overwrite'
  [[ "$(git -C "$WORKTREE" rev-parse HEAD)" == "$review" ]] || git -C "$WORKTREE" switch --detach "$review"
else
  git -C "$REPO" worktree add --detach "$WORKTREE" "$review"
fi

cd "$WORKTREE/frontend"
[[ "$(git rev-parse HEAD)" == "$review" ]] || fail 'review worktree did not reach the fetched commit'
[[ ! -L node_modules ]] || fail 'review dependencies are symlinked; cannot isolate npm installation'
printf 'Testing isolated Sterling V3 source: %s\n' "$review"

# Complete previously installed dependencies are safe to reuse in this worktree.
# A partial install fails closed; do not rm -rf or mutate the live checkout.
if [[ -f node_modules/@tailwindcss/cli/dist/index.mjs &&
      -f node_modules/hls.js/dist/hls.min.js &&
      -x node_modules/.bin/vite &&
      -x node_modules/.bin/vitest &&
      -x node_modules/.bin/playwright ]]; then
  echo 'Reusing existing isolated V3 dependencies'
elif [[ -e node_modules ]]; then
  fail 'review dependencies exist but are incomplete; inspect before npm ci'
else
  npm ci --include=dev --no-audit --no-fund --prefer-offline
fi
space "$REPO"
space "$WORKTREE"

npm run build
space "$REPO"
space "$WORKTREE"

# Collect both unit and browser evidence even when one group fails; never
# misrepresent the combined result as passing.
failed=0
if npm test -- --run --maxWorkers=2; then
  echo 'PASS: frontend unit suite'
else
  echo 'FAIL: frontend unit suite'
  failed=1
fi
space "$REPO"
space "$WORKTREE"

if CI=1 npx --no-install playwright test --config=playwright.sterling-v3.config.ts \
  e2e/sterling-v3-login-acceptance.spec.ts \
  e2e/sterling-v3-mobile-acceptance.spec.ts \
  e2e/mobile-overlays-pr-report.spec.ts \
  --project=chromium --project=webkit; then
  echo 'PASS: targeted browser suite'
else
  echo 'FAIL: targeted browser suite'
  failed=1
fi
space "$REPO"
space "$WORKTREE"

after=$(git -C "$REPO" rev-parse HEAD)
[[ "$before" == "$after" ]] || fail 'original checkout HEAD changed during V3 verification'
printf 'Original live checkout unchanged: %s\n' "$after"
(( failed == 0 )) || { echo 'BLOCKED: V3 regression evidence contains failures; do not deploy'; exit 1; }
printf 'PASS: V3 build + frontend unit + browser acceptance on %s\n' "$review"
echo 'Browser emulation is not physical phone acceptance or production release approval.'
