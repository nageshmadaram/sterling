#!/usr/bin/env bash
# Publish a committed development candidate through existing branch protection.
# The production host's existing timer performs deployment; never restart here.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0 GIT_PAGER=cat GH_PROMPT_DISABLED=1
REPO=nageshmadaram/sterling
fail() { printf 'PUBLISH_BLOCKED=%s\n' "$*" >&2; exit 2; }
phase=initializing
trap 'rc=$?; printf "PUBLISH_FAILED phase=%s exit=%s; rerun the same command to resume\n" "$phase" "$rc" >&2; exit "$rc"' ERR
[[ $# -le 1 ]] || fail 'usage: bash scripts/publish.sh [commit]'
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
ROOT="$(pwd -P)"
PROD="$(realpath -m "$HOME/Sterling")"
[[ "$ROOT" != "$PROD" ]] || fail 'PRODUCTION_CHECKOUT: use an isolated development worktree'
case "$(git remote get-url origin)" in
  https://github.com/nageshmadaram/sterling|https://github.com/nageshmadaram/sterling.git|git@github.com:nageshmadaram/sterling.git|ssh://git@github.com/nageshmadaram/sterling.git) ;;
  *) fail 'unexpected origin; refusing publication' ;;
esac
[[ -z "$(git status --porcelain --untracked-files=normal)" ]] || fail 'DIRTY_DEVELOPMENT: commit or explicitly preserve all changes first'
CANDIDATE="$(git rev-parse --verify "${1:-HEAD}^{commit}")"
TREE="$(git rev-parse "$CANDIDATE^{tree}")"
BRANCH="integration/publish-$CANDIDATE"
# Serialize publishers sharing this Git repository; separate production lock.
COMMON="$(git rev-parse --path-format=absolute --git-common-dir)"
exec 9>"$COMMON/sterling-publication.lock"
flock -n 9 || fail 'PUBLICATION_IN_PROGRESS: another publisher owns lock'
# The release UI reads first-parent merge bodies. Preserve the candidate's
# author-written summary/details there, not solely in an unmerged child or PR.
BODY_FILE="$(mktemp "$COMMON/sterling-publication-body-XXXXXX")"
trap 'rm -f -- "$BODY_FILE"' EXIT
git show -s --format=%B "$CANDIDATE" > "$BODY_FILE"
phase=fetch
fetch_refs() {
  timeout 60s git fetch --no-tags origin \
    refs/heads/main:refs/remotes/origin/main \
    refs/heads/dev:refs/remotes/origin/dev
}
fetch_refs
MAIN="$(git rev-parse origin/main)"
DEV="$(git rev-parse origin/dev)"
# Resume a previously merged candidate by exact tree and ancestry, even if
# its temporary branch was cleaned. Never rewrite unrelated canonical history.
if git merge-base --is-ancestor "$CANDIDATE" "$MAIN"; then
  [[ "$(git rev-parse "$MAIN^{tree}")" == "$TREE" ]] ||
    fail 'SUPERSEDED: candidate is already in main, but main contains newer content; no changes made'
  RELEASE="$MAIN"
else
  git merge-base --is-ancestor "$MAIN" "$CANDIDATE" ||
    fail 'STALE_CANDIDATE: reconcile current main in development worktree'
  git merge-base --is-ancestor "$DEV" "$CANDIDATE" ||
    fail 'DEV_DIVERGED: reconcile dev without overwriting commits'
  phase=protected_pr
  timeout 30s gh auth status --hostname github.com
  timeout 60s git push origin "$CANDIDATE:refs/heads/$BRANCH"
  PR="$(timeout 30s gh pr list --repo "$REPO" --head "$BRANCH" --base main \
    --state open --json number,headRefOid \
    --jq "map(select(.headRefOid == \"$CANDIDATE\")) | .[0].number // empty")"
  if [[ -z "$PR" ]]; then
    PR="$(timeout 60s gh pr create --repo "$REPO" --head "$BRANCH" --base main \
      --title "Publish Sterling ${CANDIDATE:0:12}" \
      --body-file "$BODY_FILE")"
  fi
  fetch_refs
  [[ "$(git rev-parse origin/main)" == "$MAIN" ]] ||
    fail 'MAIN_ADVANCED: reconcile before merging'
  # GitHub applies its normal protection policy. No admin bypass or force push.
  phase=merge
  if ! timeout 90s gh pr merge "$PR" --repo "$REPO" --merge --match-head-commit "$CANDIDATE" --body-file "$BODY_FILE"; then
    printf 'MERGE_RESPONSE_UNCERTAIN: checking canonical main before any retry\n' >&2
  fi
  fetch_refs
  RELEASE="$(git rev-parse origin/main)"
  git merge-base --is-ancestor "$CANDIDATE" "$RELEASE" ||
    fail 'PR_NOT_MERGED: inspect GitHub branch requirements; rerun to resume'
  [[ "$(git rev-parse "$RELEASE^{tree}")" == "$TREE" ]] ||
    fail 'MERGED_TREE_MISMATCH: main advanced concurrently; inspect before syncing dev'
fi
phase=sync_dev
fetch_refs
[[ "$(git rev-parse origin/main)" == "$RELEASE" ]] ||
  fail 'MAIN_ADVANCED: do not synchronize stale release'
git merge-base --is-ancestor origin/dev "$RELEASE" ||
  fail 'DEV_DIVERGED: preserve dev and reconcile explicitly'
if [[ "$(git rev-parse origin/dev)" != "$RELEASE" ]]; then
  timeout 60s git push origin "$RELEASE:refs/heads/dev"
fi
fetch_refs
[[ "$(git rev-parse origin/main)" == "$RELEASE" && "$(git rev-parse origin/dev)" == "$RELEASE" ]] ||
  fail 'CANONICAL_REFS_CHANGED: inspect current main/dev'
# Keep this exact candidate worktree ready for the next change without
# resetting, stashing or touching a worktree that has advanced independently.
if [[ "$(git rev-parse HEAD)" == "$CANDIDATE" && "$CANDIDATE" != "$RELEASE" ]]; then
  if [[ -z "$(git status --porcelain --untracked-files=normal)" ]] &&
      git merge --ff-only "$RELEASE"; then
    printf 'DEVELOPMENT_BASE_UPDATED=%s\n' "$RELEASE"
  else
    printf 'PUBLISH_ADVISORY=Published successfully; development worktree retained; reconcile before next change\n' >&2
  fi
fi
printf 'PUBLISHED=%s\nDEPLOYMENT=QUEUED_BY_HOST_TIMER (not yet verified)\n' "$RELEASE"
