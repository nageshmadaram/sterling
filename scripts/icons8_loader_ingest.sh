#!/usr/bin/env bash
# Add an Icons8 animated illustration to the loader library.
#
#   1. Download the full-size WebM for an illustration you are licensed for
#      (Icons8 "get_illustration_animation", format webm: VP9 with alpha).
#   2. scripts/icons8_loader_ingest.sh <workspace>-<slug> <downloaded.webm>
#   3. Append an entry to frontend/src/components/icons8/loaderLibrary.ts.
#
# Output: frontend/public/loaders/<id>.webm (280px, 20fps, alpha) and
#         frontend/public/loaders/<id>.webp (transparent still for WebKit and
#         reduced motion), typically 30-200 KB and ~8 KB.
set -euo pipefail
id="${1:?usage: $0 <id e.g. radio-vinyl> <source.webm>}"
src="${2:?usage: $0 <id> <source.webm>}"
[[ "$id" =~ ^(kite|radio|tv)-[a-z0-9-]+$ ]] || { echo "id must look like kite-*, radio-* or tv-*" >&2; exit 2; }
out="$(cd "$(dirname "$0")/.." && pwd)/frontend/public/loaders"
mkdir -p "$out"
# libvpx-vp9 must also decode, or ffmpeg drops the alpha plane.
ffmpeg -loglevel error -y -c:v libvpx-vp9 -i "$src" -vf "fps=20,scale=280:280:flags=lanczos" \
  -c:v libvpx-vp9 -pix_fmt yuva420p -b:v 0 -crf 38 -row-mt 1 -an "$out/$id.webm"
duration="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")"
still="$(python3 -c "print(round(float('$duration')*0.45,2))")"
ffmpeg -loglevel error -y -c:v libvpx-vp9 -ss "$still" -i "$src" -frames:v 1 \
  -vf "scale=280:280:flags=lanczos" -c:v libwebp -q:v 80 "$out/$id.webp"
ls -l "$out/$id.webm" "$out/$id.webp"
echo "Now add { id: '$id', workspace: '${id%%-*}', title: '...', source: '<icons8 id>', style: '<style>' } to loaderLibrary.ts"
