#!/usr/bin/env bash
# Rebuild the shared media assets, then regenerate everything that embeds them:
# backend/app/media_templates/tv.html and the standalone sterling-iptv and
# sterling-radio pages. Deterministic: a second run changes nothing.
#
# Usage: npm --prefix frontend run media:exports
#        (the pre-commit hook from scripts/install_hooks.sh runs it for you)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/frontend"
node scripts/build-media-styles.mjs
cd "$ROOT"
python3 scripts/embed_tv_mobile.py
python3 scripts/export_sterling_radio.py
