#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# video-assets.sh: put the raw takes and the stills the demo video uses into video/assets/.
#
# The takes come from scripts/qnx-video-takes.sh (folder OPENPLC_QNX_RAKAMAN, outside the repository);
# the stills come from docs/. video/assets/ is ignored by git: the takes are too large to commit and
# results/qnx/video-takes.log already records their sha256. The list of files is video/assets.txt.
#
# Every take becomes H.264 mp4 with a keyframe every half second, so the renderer can start a clip at any
# media time. Usage: scripts/video-assets.sh   (then: python3 -P -E ~/hackathon/pakej video bina <repo>)
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
TAKES=${OPENPLC_QNX_RAKAMAN:-$HOME/.local/state/openplc-qnx/rakaman}
LIST=$ROOT/video/assets.txt
DEST=$ROOT/video/assets

die() { echo "video-assets: $*" >&2; exit 1; }
for t in ffmpeg ffprobe; do command -v "$t" >/dev/null || die "$t is not on PATH"; done
[ -f "$LIST" ] || die "missing $LIST"
mkdir -p "$DEST"

# assets.txt lines: <kind> <source> <name in video/assets> [ffmpeg -vf filter, e.g. a crop]
#   kind = take (from TAKES) | still (from the repo). A take is made again only when its source or assets.txt is newer.
while read -r kind src name vf; do
  case "$kind" in ''|'#'*) continue ;; esac
  case "$kind" in
    take)
      [ -f "$TAKES/$src" ] || die "take $src not found in $TAKES (run scripts/qnx-video-takes.sh)"
      if [ ! -f "$DEST/$name" ] || [ "$TAKES/$src" -nt "$DEST/$name" ] || [ "$LIST" -nt "$DEST/$name" ]; then
        ffmpeg -nostdin -loglevel error -y -i "$TAKES/$src" -an -vf "${vf:-null}" -c:v libx264 -preset veryfast -crf 18 \
          -pix_fmt yuv420p -r 30 -g 15 -movflags +faststart "$DEST/$name.tmp.mp4" && mv "$DEST/$name.tmp.mp4" "$DEST/$name"
      fi ;;
    still)
      [ -f "$ROOT/$src" ] || die "still $src not found"
      cp "$ROOT/$src" "$DEST/$name" ;;
    *) die "unknown kind '$kind' in $LIST" ;;
  esac
  printf '%s %s\n' "$name" "$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$DEST/$name" 2>/dev/null || echo still)"
done < "$LIST"
