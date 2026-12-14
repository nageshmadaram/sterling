#!/usr/bin/env bash
# Bootstrap current canonical deployment without racing a linked publisher.
set -Eeuo pipefail
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
common="$(git rev-parse --path-format=absolute --git-common-dir)"
(
  exec 8>"$common/sterling-publication.lock"
  if ! flock -w 60 8; then
    echo 'DEPLOY_DEFERRED=GIT_WRITE_BUSY'
    exit 75
  fi
  git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
)
# The worker reacquires the common lock before its own fetch and mutations.
git show origin/main:scripts/deploy.sh | /bin/bash -s -- --poll
