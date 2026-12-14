#!/bin/sh
# Turn the tour frames from `npm run screenshots` into the README animation.
# ffmpeg is a maintainer tool only: nothing in OpenOps needs it to build, test or run.
# Usage: scripts/make-gif.sh [frames-dir] [out.gif]
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
frames=${1:-$here/test-results/frames}
out=${2:-$here/../docs/images/demo.gif}

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg not found: install it (macOS: brew install ffmpeg; Ubuntu: sudo apt install ffmpeg)." >&2
  exit 1
fi
if [ ! -f "$frames/01.png" ]; then
  echo "No frames in $frames: run 'npm run screenshots' against the demo first." >&2
  exit 1
fi

mkdir -p "$(dirname "$out")"
# Two seconds per frame, one palette for the whole tour, no dithering (flat UI colours), loop forever.
ffmpeg -v error -y -framerate 0.5 -i "$frames/%02d.png" \
  -vf "split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]paletteuse=dither=none" \
  -loop 0 "$out"
echo "wrote $out ($(wc -c < "$out" | tr -d ' ') bytes)"
