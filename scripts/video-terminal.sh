#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Play a steps file on the QNX target for a terminal recording (slice P22).
#
#   scripts/video-terminal.sh STEPS-FILE
#
# Each command line is typed out after a root prompt and then really runs as root on the target
# (scripts/lib-qnx.sh qnx_root); its output is shown as it comes. "@pause N" waits on camera,
# "@say TEXT" prints a dim comment line. A failing command does not stop the take: refusals are
# part of the demo. scripts/qnx-video-takes.sh runs this inside asciinema.
# Educational prototype, not for controlling real machinery.
set -uo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

STEPS=${1:?usage: $0 STEPS-FILE}
TYPE_S=${VIDEO_TYPE_S:-0.03}
PROMPT=${VIDEO_PROMPT:-'root@qnx:~# '}
[ -f "$STEPS" ] || die "no steps file $STEPS"

type_out() {
  local s=$1 i
  for ((i = 0; i < ${#s}; i++)); do printf '%s' "${s:i:1}"; sleep "$TYPE_S"; done
  printf '\n'
}

while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in
    ''|'#'*) continue ;;
    '@pause '*) sleep "${line#@pause }" ;;
    '@say '*) printf '\033[2m# %s\033[0m\n' "${line#@say }"; sleep 1 ;;
    *)
      printf '\033[1;32m%s\033[0m' "$PROMPT"
      type_out "$line"
      printf '%s 2>&1\n' "$line" | qnx_root | tr -d '\r'
      sleep 1.2 ;;
  esac
done < "$STEPS"
printf '\033[1;32m%s\033[0m\n' "$PROMPT"
sleep 1
