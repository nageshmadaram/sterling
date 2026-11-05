#!/usr/bin/env bash
# Pre-commit: when a commit changes anything the TV/Radio exports embed,
# regenerate them and stage the refreshed pages, so they never fall behind
# (tests/mediaExports.test.ts). Installed by scripts/install_hooks.sh.
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
INPUTS='^(frontend/public/media/|frontend/media/|frontend/tv-mobile/|frontend/public/tv/|frontend/public/radio/|frontend/src/art/glyphs/|frontend/scripts/(glyph-css|build-media-styles)\.mjs|frontend/tailwind\.media\.config\.mjs|backend/app/media_templates/|scripts/(embed_tv_mobile|export_sterling_tv|export_sterling_radio)\.py)'
OUTPUTS=(backend/app/media_templates/tv.html sterling-iptv/sterling-iptv.html sterling-radio/sterling-radio.html)
git diff --cached --name-only --diff-filter=ACMRD | grep -Eq "$INPUTS" || exit 0
if [[ ! -d "$ROOT/frontend/node_modules" ]] || ! command -v python3 >/dev/null; then
  echo "pre-commit: media sources changed but frontend/node_modules or python3 is missing;" >&2
  echo "pre-commit: run 'npm --prefix frontend run media:exports' and commit the exports." >&2
  exit 0
fi
before=$(git diff --name-only -- "${OUTPUTS[@]}")
if ! log=$(bash "$ROOT/scripts/sync_media_exports.sh" 2>&1); then
  echo "$log" >&2
  echo "pre-commit: regenerating TV/Radio exports failed (see above)" >&2
  exit 1
fi
after=$(git diff --name-only -- "${OUTPUTS[@]}")
# Stage only exports this run changed; an export that already had unstaged
# edits is left for you to review.
staged=()
for f in $after; do grep -qx "$f" <<<"$before" || { git add -- "$f"; staged+=("$f"); }; done
[[ ${#staged[@]} -eq 0 ]] || echo "pre-commit: regenerated and staged ${staged[*]}"
