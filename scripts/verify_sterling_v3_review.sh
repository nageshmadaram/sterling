#!/usr/bin/env bash
# Sterling V3 read-only UI acceptance; NOT a release or deployment script.
# Does not switch the production checkout, restart services or touch broker data.
set -Eeuo pipefail

readonly REPO="${STERLING_REVIEW_SOURCE:-$HOME/Sterling}"
readonly WORKTREE="${STERLING_V3_WORKTREE:-$HOME/Sterling-v3-review}"
readonly BRANCH="design/sterling-experience-v3-20261118"
readonly TRACKING="refs/remotes/origin/$BRANCH"
readonly REQUIRED_FREE_KIB=8388608 # Conservative 8 GiB reserve, not a measured npm requirement.

fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }

command -v git >/dev/null 2>&1 || fail 'git unavailable'
command -v node >/dev/null 2>&1 || fail 'node unavailable'
command -v npm >/dev/null 2>&1 || fail 'npm unavailable'
[[ -d "$REPO" ]] || fail "repository path missing: $REPO"
[[ -d "$(dirname "$WORKTREE")" ]] || fail 'review worktree parent directory missing'
[[ ! -e "$WORKTREE" ]] || fail "review worktree already exists: $WORKTREE (inspect rather than overwrite)"
[[ "$(git -C "$REPO" rev-parse --is-inside-work-tree 2>/dev/null)" == true ]] || fail 'not a Git checkout'

free_kib=$(df -Pk "$(dirname "$WORKTREE")" | awk 'NR==2{print $4}')
[[ "$free_kib" =~ ^[0-9]+$ ]] || fail 'free disk capacity could not be verified'
(( free_kib >= REQUIRED_FREE_KIB )) || fail 'less than 8 GiB free, refusing dependency installation'

before=$(git -C "$REPO" rev-parse HEAD)
printf 'Live checkout remains at: %s\n' "$before"

git -C "$REPO" fetch --no-tags origin "refs/heads/$BRANCH:$TRACKING"
review=$(git -C "$REPO" rev-parse "$TRACKING^{commit}")
[[ "$review" =~ ^[a-f0-9]{40}$ ]] || fail 'unverified review commit'
git -C "$REPO" worktree add --detach "$WORKTREE" "$review"

# Every command below runs from the isolated checkout.
cd "$WORKTREE/frontend"
test "$(git rev-parse HEAD)" = "$review" || fail 'review checkout SHA changed'
printf 'Testing isolated Sterling V3 source: %s\n' "$review"

npm ci --no-audit --no-fund
npm run build
npm test -- --run
# CI=1 prevents reusing any existing Vite server on this host. All accepted
# specs mock backend auth, broker and media responses and must not use live APIs.
CI=1 npx playwright test \
  e2e/sterling-v3-login-acceptance.spec.ts \
  e2e/sterling-v3-mobile-acceptance.spec.ts \
  e2e/mobile-overlays-pr-report.spec.ts \
  --project=chromium --project=webkit

after=$(git -C "$REPO" rev-parse HEAD)
[[ "$before" = "$after" ]] || fail 'original checkout HEAD changed during acceptance'
printf 'PASS: frontend build, unit and browser acceptance completed on %s\n' "$review"
printf 'PASS: original checkout HEAD still %s\n' "$after"
printf 'NOTE: Browser emulation is not physical iPhone/Android acceptance or production release approval.\n'
