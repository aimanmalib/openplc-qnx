#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
#
# Record the OpenPLC Editor clip (ADR 0036): the Editor from UPSTREAM editor_version, headless on this
# machine, connects to the runtime on the QNX target through an SSH tunnel and uploads the tank program.
# The steps are data (demo/tank/video/editor-steps.json); scripts/editor-clip.mjs drives the Editor and
# records the screen. Video files stay outside the repository; the log goes to results/qnx/editor-clip.log.
#
#   scripts/editor-clip.sh            record: segments -> $OPENPLC_QNX_RAKAMAN/editor.webm, log without a final line
#   scripts/editor-clip.sh --final MP4 add the finished clip (length, sha256) to the log, then --check
#   scripts/editor-clip.sh --check [LOG [MP4]]  exit 0 when the log has the QNX header, only PASS steps and a
#                                     final clip within the steps file's clip.min_s..max_s; with MP4, its sha256
#                                     must be the final line's
#
# Env: OPENPLC_QNX_STATE (default ~/.local/state/openplc-qnx), OPENPLC_QNX_RAKAMAN (default $state/rakaman),
#      CLIP_WORK_DIR (the Editor's project and profile for the take, default /tmp/openplc-editor/clip; never
#      under HOME, because the Editor's Console shows that folder on screen), EDITOR_STEPS (steps file), CLIP_LOG (log file), CLIP_RUNTIME_IP (local address the tunnel listens on and
#      the Editor connects to, default 127.0.0.1; the Editor's runtime port is fixed at 8443),
#      OPENPLC_QNX_ADMIN_FILE (the runtime user file the other qnx-*.sh scripts use; required to record,
#      optional for --check; kept outside the repository, never copied or printed).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="${OPENPLC_QNX_STATE:-$HOME/.local/state/openplc-qnx}"
rakaman="${OPENPLC_QNX_RAKAMAN:-$state/rakaman}"
steps="${EDITOR_STEPS:-$repo/demo/tank/video/editor-steps.json}"
log="${CLIP_LOG:-$repo/results/qnx/editor-clip.log}"
admin="${OPENPLC_QNX_ADMIN_FILE:-}"
ip="${CLIP_RUNTIME_IP:-127.0.0.1}"
work="${CLIP_WORK_DIR:-/tmp/openplc-editor/clip}"

die() { echo "editor-clip: $*" >&2; exit 1; }
setting() { python3 -I -c 'import json,sys;d=json.load(open(sys.argv[1]))
for k in sys.argv[2].split("."): d=d[k]
print(d)' "$steps" "$1"; }
length_s() { ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$1" | cut -d. -f1; }

# check LOG: the rules a finished clip log must meet (also run by the gate through tests).
check() {
  local f=$1 mp4=${2:-} min max secs sha bad=0
  [ -r "$f" ] || { echo "check: no log at $f"; return 1; }
  min=$(setting clip.min_s); max=$(setting clip.max_s)
  head -n 1 "$f" | grep -q '^# uname -a: QNX ' || { echo "check: first line is not the QNX uname header"; bad=1; }
  grep -q '^PASS ' "$f" || { echo "check: no PASS step"; bad=1; }
  ! grep -q '^FAIL ' "$f" || { echo "check: a step failed"; bad=1; }
  ! grep -Eqi 'password *[:=] *[^ *]' "$f" || { echo "check: the log looks like it holds a password"; bad=1; }
  if [ -n "$admin" ] && [ -r "$admin" ]; then
    # The stored password must never reach the log (compared in Python so it is not on a command line).
    python3 -I -c 'import json,sys;p=json.load(open(sys.argv[1])).get("password","");sys.exit(1 if p and p in open(sys.argv[2]).read() else 0)' \
      "$admin" "$f" || { echo "check: the runtime user's password is in the log"; bad=1; }
  fi
  secs=$(sed -n 's/^final: .* length_s=\([0-9]*\) .*/\1/p' "$f" | tail -n 1)
  if [ -z "$secs" ]; then echo "check: no final clip line"; bad=1
  elif [ "$secs" -lt "$min" ] || [ "$secs" -gt "$max" ]; then echo "check: final clip is $secs s, outside $min..$max s"; bad=1
  fi
  if [ -n "$mp4" ]; then
    sha=$(sed -n 's/^final: .* sha256=\([0-9a-f]*\)$/\1/p' "$f" | tail -n 1)
    [ -r "$mp4" ] && [ "$(sha256sum "$mp4" | cut -d' ' -f1)" = "$sha" ] \
      || { echo "check: $mp4 is not the clip on the final line"; bad=1; }
  fi
  [ "$bad" = 0 ] && echo "check: $f OK (final clip $secs s)"
  return "$bad"
}

case "${1:-}" in
  --check) check "${2:-$log}" "${3:-}"; exit ;;
  --final)
    mp4=${2:-}; [ -s "$mp4" ] || die "--final needs the finished clip file"
    sed -i '/^final: /d' "$log"
    echo "final: $(basename "$mp4") length_s=$(length_s "$mp4") sha256=$(sha256sum "$mp4" | cut -d' ' -f1)" >> "$log"
    check "$log" "$mp4"; exit ;;
  "") ;;
  *) echo "usage: $0 [--check [LOG] | --final MP4]" >&2; exit 2 ;;
esac

# shellcheck source=scripts/lib-qnx.sh
. "$repo/scripts/lib-qnx.sh"
for tool in xvfb-run node ffmpeg ffprobe ssh; do command -v "$tool" >/dev/null || die "$tool is not installed"; done
[ -n "$admin" ] && [ -r "$admin" ] || die "set OPENPLC_QNX_ADMIN_FILE to the runtime user file (scripts/runtime-check.py creates it)"
case "$work/" in "$HOME"/*|"$state"/*|"$repo"/*) die "CLIP_WORK_DIR must be outside HOME: the Editor's Console shows it on screen" ;; esac
case "$work" in /tmp/?*|/var/tmp/?*) ;; *) die "CLIP_WORK_DIR must be a folder under /tmp or /var/tmp (the driver empties it)" ;; esac
qnx_require_target

version="$(sed -n 's/^editor_version=//p' "$repo/UPSTREAM" | head -n 1)"
app_root="$state/editor/app-$version/squashfs-root"
driver="$state/editor/driver"
[ -x "$app_root/open-plc-editor" ] && [ -d "$driver/node_modules/playwright-core" ] \
  || die "the Editor $version is not extracted yet: run scripts/editor-build.sh once"

# The Editor always talks to port 8443, so the tunnel listens on $ip:8443.
if (exec 3<>"/dev/tcp/$ip/8443") 2>/dev/null; then die "$ip:8443 is already in use; set CLIP_RUNTIME_IP to another loopback address"; fi
ssh -F "$QNX_CFG" -o BatchMode=yes -o ExitOnForwardFailure=yes -N -L "$ip:8443:127.0.0.1:$OPENPLC_HTTPS_PORT" "$QNX_HOST" &
tunnel=$!
trap 'kill $tunnel 2>/dev/null || true' EXIT
for _ in $(seq 1 30); do (exec 3<>"/dev/tcp/$ip/8443") 2>/dev/null && break; kill -0 "$tunnel" || die "the tunnel closed"; sleep 1; done

# The tank plant runs on the target for the take, so level and pump move (steps file: plant.io, plant.run_s).
plant_io=$(setting plant.io); plant_s=$(setting plant.run_s)
# shellcheck disable=SC2016  # $p and $! expand on the target
qnx_ssh "cd '$OPENPLC_PORT_DIR/demo/tank' && { python3 plant.py --io '$plant_io' > /tmp/clip-plant.log 2>&1 & p=\$!;
  echo \$p > /tmp/clip-plant.pid; sleep '$plant_s'; kill \$p 2>/dev/null; }" >/dev/null 2>&1 &
plant=$!
trap 'qnx_ssh "kill \$(cat /tmp/clip-plant.pid) 2>/dev/null" >/dev/null 2>&1 || true; kill $plant $tunnel 2>/dev/null || true' EXIT

segs="$rakaman/editor-segments"
mkdir -p "$rakaman" "$(dirname "$log")"
rm -rf "$segs"
header=$(qnx_log_header)
mode=$(setting mode)
size="$(setting screen.width)x$(setting screen.height)"

STEPS_FILE="$steps" EDITOR_BIN="$app_root/open-plc-editor" PLAYWRIGHT_DIR="$driver" \
PROJECT_SRC="$repo/demo/tank/editor/tank-st" WORK_DIR="$work" RUNTIME_IP="$ip" RUNTIME_ADMIN="$admin" \
SEG_DIR="$segs" REPO="$repo" \
  timeout 1500 xvfb-run -a -s "-screen 0 ${size}x24" node "$repo/scripts/editor-clip.mjs" || true

# Join the segments without re-encoding (stream copy); the finished mp4 is made from editor.webm elsewhere.
raw="$rakaman/editor.webm"
rm -f "$raw"
if ls "$segs"/seg-*.webm >/dev/null 2>&1; then
  for s in "$segs"/seg-*.webm; do printf "file '%s'\n" "$s"; done > "$segs/list.txt"
  nice -n 10 ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$segs/list.txt" -c copy "$raw"
fi

{
  echo "$header"
  echo "# Educational prototype, not for controlling real machinery."
  echo "# OpenPLC Editor $version (UPSTREAM editor_version) on this machine, runtime on the QNX target above."
  if [ "$mode" = a ]; then
    echo "# mode a: the Editor builds the tank program and uploads it to the runtime (Build and upload)."
  else
    echo "# mode b: the Editor builds the tank program; it goes up over the runtime's REST API, the API the Editor uses."
  fi
  echo "# plant: demo/tank/plant.py --io $plant_io on the target during the take."
  echo "# Steps: demo/tank/video/editor-steps.json. Steps marked 'not recorded' ran with the screen recorder stopped."
  echo
  # steps.tsv: id, PASS|FAIL, action, rec|norec, segment, note
  while IFS=$'\t' read -r id res act rec seg note; do
    [ "$rec" = rec ] && where="recorded, $seg" || where="not recorded"
    echo "$res $id ($act; $where${note:+; $note})"
  done < "$work/steps.tsv"
  [ -f "$work/clip-ok" ] || echo "FAIL the take did not finish (see the driver's work folder)"
  echo
  if [ -s "$raw" ]; then
    echo "raw: $(basename "$raw") length_s=$(length_s "$raw") sha256=$(sha256sum "$raw" | cut -d' ' -f1)"
  else
    echo "FAIL no recording was made"
  fi
} > "$log"
cat "$log"
[ -f "$work/clip-ok" ] && [ -s "$raw" ] || exit 1
rm -rf "$work"   # kept only after a failed take, for its fail-*.png and editor-failure.txt
echo "editor-clip: next, make the 1920x1080 H.264 clip from $raw and run: $0 --final <clip.mp4>"
