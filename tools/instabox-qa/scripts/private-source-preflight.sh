#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$ROOT/reports" "$ROOT/repos"
echo 'Sterling private-source preflight (read-only; no broker session or deployment)'
if ! gh auth status >/dev/null 2>&1; then
  echo 'BLOCKED: InstaBox GitHub CLI is not authenticated for the private Sterling repository.'
  echo 'Use the approved read-only GitHub authorization flow. Never paste a token into chat.'
  exit 2
fi
# Caller credentials must have least-privilege read access.
REPO=nageshmadaram/sterling
if ! gh api "repos/$REPO" --jq '.full_name' 2>/dev/null | grep -Fxq "$REPO"; then
  echo 'BLOCKED: Connected GitHub user lacks repository read access.'
  exit 3
fi
main_sha="$(gh api "repos/$REPO/git/ref/heads/main" --jq '.object.sha')"
[[ "$main_sha" =~ ^[a-f0-9]{40}$ ]] || exit 4
echo "VERIFIED remote main SHA: $main_sha"
if [[ "${1:-}" == '--clone' ]]; then
  target="$ROOT/repos/sterling"
  [[ ! -e "$target" ]] || { echo 'Refused: existing clone must be reviewed separately'; exit 5; }
  git clone --filter=blob:none --depth=1 "https://github.com/$REPO.git" "$target"
  [[ "$(git -C "$target" rev-parse HEAD)" == "$main_sha" ]] || { echo 'Refused: main changed during clone'; exit 6; }
  echo "SOURCE_CLONE_VERIFIED: $target, $main_sha"
else
  echo 'Private source is accessible. No source clone requested.'
fi
