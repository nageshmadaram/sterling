#!/usr/bin/env bash
# Create development checkout without touching production source or services.
set -Eeuo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_PAGER=cat
fail() { printf 'WORKTREE_BLOCKED=%s\n' "$*" >&2; exit 2; }
[[ $# == 2 ]] || fail 'usage: bash scripts/dev-worktree.sh engineering/NAME /absolute/path'
BRANCH="$1"
case "$BRANCH" in engineering/*|feature/*|fix/*|integration/*) ;; *) fail 'use a noncanonical development branch' ;; esac
git check-ref-format --branch "$BRANCH" >/dev/null
[[ "$2" == /* ]] || fail 'explicit absolute destination required'
DEST="$(realpath -m "$2")"
ROOT="$(realpath "$(git rev-parse --show-toplevel)")"
PROD="$(realpath -m "$HOME/Sterling")"
case "$DEST/" in "$ROOT/"*|"$PROD/"*) fail 'destination must be outside existing checkout and production root' ;; esac
case "$PROD/" in "$DEST/"*) fail 'destination cannot contain production root' ;; esac
[[ ! -e "$DEST" && ! -L "$DEST" ]] || fail 'destination already exists; preserve it'
[[ -d "$(dirname "$DEST")" ]] || fail 'destination parent must exist on intended mounted filesystem'
COMMON="$(git rev-parse --path-format=absolute --git-common-dir)"
GUARD="$ROOT/scripts/sterling_card_workspace.py"
[[ -f "$GUARD" ]] || fail 'managed card workspace guard missing'
/usr/bin/python3 -B "$GUARD" "$ROOT" "$COMMON" "$DEST" || fail 'card workspace verification failed'
# Keep Git helper scratch on the same verified card; do not use /tmp.
SCRATCH="$(mktemp -d "$(dirname "$DEST")/.sterling-git-tmp.XXXXXXXX")"
trap 'rmdir -- "$SCRATCH" 2>/dev/null || true' EXIT
export TMPDIR="$SCRATCH" TMP="$SCRATCH" TEMP="$SCRATCH"
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
/usr/bin/python3 -B "$GUARD" "$ROOT" "$COMMON" "$DEST" "$SCRATCH" || fail 'card workspace verification failed after fetch'
BASE="$(git rev-parse origin/main)"
git worktree add -b "$BRANCH" "$DEST" "$BASE"
printf 'DEVELOPMENT_WORKTREE=%s\nBASE=%s\nBRANCH=%s\n' "$DEST" "$BASE" "$BRANCH"
printf 'Develop and commit in this worktree only; publish with bash scripts/publish.sh.\n'
