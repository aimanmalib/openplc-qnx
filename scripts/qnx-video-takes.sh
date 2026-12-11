#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Raw takes for the demo video, recorded from the QNX target (slice P22).
#
#   scripts/qnx-video-takes.sh     run through the host's browser-test queue (Playwright)
#
# Writes the takes OUTSIDE the repository, to OPENPLC_QNX_RAKAMAN (default
# ~/.local/state/openplc-qnx/rakaman), and the record of the run to results/qnx/video-takes.log:
#   install.cast/.mp4    the installer's one command on the target (demo/tank/video/install-steps.txt)
#   tank-term.cast/.mp4  /dev/openplc, the stop input and kill -9 of the REST server
#                        (demo/tank/video/terminal-steps.txt), recorded at the same time as
#   tank-page.webm       the tank page served by web.py on the target, 1920x1080
#   advisor-term.cast/.mp4  the advisor as a user that is not root: its sentences, a refused write, then
#                        kill -9 of the advisor while the PLC keeps the tank (demo/tank/video/advisor-steps.txt),
#                        recorded at the same time as
#   tank-page-advisor.webm  the tank page with its Advisor panel, which turns to "not running" after the kill
#   codelab-en.webm, codelab-ms.webm   the committed codelab pages, scrolled
# The tank program is the Editor-built payload with the /dev/openplc plugin on at OPENPLC_ADVISOR_DEVFS_MODE
# (any user may read; ADR 0031). plant.py and web.py run on the target with --io devfs as root; the advisor runs
# in the background as OPENPLC_ADVISOR_ID, rules only (no network). The usual 0660 bundle is uploaded at the end.
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

OUT=${OPENPLC_QNX_RAKAMAN:-$HOME/.local/state/openplc-qnx/rakaman}
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
WEB_PORT=${OPENPLC_TANK_WEB_PORT:-8080}
HOLD_S=${HOLD_S:-300}          # how long plant.py and web.py run on the target
SETTLE_S=${SETTLE_S:-15}       # pump cycles before the takes start
PAGE_S=${PAGE_S:-100}          # length of the tank page take; covers the terminal take
ADVISOR_PAGE_S=${ADVISOR_PAGE_S:-90}  # length of the page take with the advisor; covers the advisor take
COLS=${VIDEO_COLS:-100}; ROWS=${VIDEO_ROWS:-26}; FONT=${VIDEO_FONT_SIZE:-22}
STEPS_DIR=$REPO_ROOT/demo/tank/video
ADVISOR_STATE=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["advisor"]["state_file"])' \
  "$REPO_ROOT/demo/tank/tank.toml")
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-t4.sh or qnx-check.sh first"
for t in asciinema agg ffmpeg ffprobe; do command -v "$t" >/dev/null || die "$t is not on PATH"; done

qnx_require_target
mkdir -p "$RESULTS_QNX" "$OUT"
log=$RESULTS_QNX/video-takes.log
work=$(mktemp -d)
tank_pid=; page_pid=
trap 'rm -rf "$work"; for p in $tank_pid $page_pid ${QNX_TUNNEL_PID:-}; do kill "$p" 2>/dev/null; done; true' EXIT

# cast_to_mp4 NAME: NAME.cast -> NAME.mp4 (agg renders a GIF; ffmpeg makes an even-sized H.264 file)
cast_to_mp4() {
  agg --font-size "$FONT" --theme github-dark --idle-time-limit 3 "$OUT/$1.cast" "$work/$1.gif" >/dev/null 2>&1 &&
    ffmpeg -loglevel error -y -i "$work/$1.gif" -movflags +faststart -pix_fmt yuv420p \
      -vf 'pad=ceil(iw/2)*2:ceil(ih/2)*2' "$OUT/$1.mp4"
}
# take NAME STEPS: one asciinema recording of scripts/video-terminal.sh STEPS
take() {
  asciinema rec --overwrite -q --cols "$COLS" --rows "$ROWS" \
    -c "bash '$REPO_ROOT/scripts/video-terminal.sh' '$2'" "$OUT/$1.cast" >/dev/null 2>&1
}
# cast_text NAME: the text a recording shows (output events joined; a typed command is one event per key)
cast_text() {
  python3 -c 'import json, sys
ev = [json.loads(l) for l in open(sys.argv[1]).read().splitlines()[1:] if l.strip()]
print("".join(e[2] for e in ev if e[1] == "o").replace("\r", ""))' "$OUT/$1.cast"
}
# seen NAME TEXT: PASS when the recording shows TEXT. A miss fails the run at the end but does not stop
# the later takes (checks=1, not rc).
seen() {
  if cast_text "$1" | grep -F -- "$2" >/dev/null; then echo "PASS $1 shows: $2"; else echo "FAIL $1 does not show: $2"; checks=1; fi
}

rc=0
checks=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo "# Raw takes for the demo video. The files stay outside the repository; their names, lengths and sha256 are below."
  echo
  echo "## install take (demo/tank/video/install-steps.txt)"
  qnx_push_repo
  take install "$STEPS_DIR/install-steps.txt" || rc=$?
  seen install "install-qnx.sh"
  echo
  echo "## restart the runtime and upload the tank program with /dev/openplc on (mode $OPENPLC_ADVISOR_DEVFS_MODE)"
  qnx_tank_bundle "$OPENPLC_ADVISOR_DEVFS_MODE" "$work/program.zip" || rc=$?
  qnx_tank_bundle "" "$work/usual.zip" || rc=$?
  printf '%s\n' "openplc-ctl restart >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  qnx_tunnel "$OPENPLC_HTTPS_PORT" "$WEB_PORT"
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold 5 --every 5 || rc=$?
  if [ "$rc" = 0 ]; then
    echo
    echo "## plant.py and web.py --io devfs on the target for $HOLD_S s; the advisor as $OPENPLC_ADVISOR_ID"
    printf '%s\n' "cd '$OPENPLC_PORT_DIR/demo/tank' && echo 0 > /dev/openplc/ix/0.3 && rm -f '$ADVISOR_STATE' &&
      { python3 plant.py --io devfs > /tmp/video-plant.log 2>&1 & p1=\$!;
        python3 web.py --io devfs --port '$WEB_PORT' > /tmp/video-web.log 2>&1 & p2=\$!;
        ( cd ../advisor && exec on -u '$OPENPLC_ADVISOR_ID' python3 advisor.py --mode rule --count 0 ) \
          > /tmp/video-advisor.log 2>&1 & p3=\$!; echo \$p3 > /tmp/video-advisor.pid;
        sleep '$HOLD_S'; kill \$p1 \$p2 \$p3 2>/dev/null; wait; echo 'plant.py, web.py and the advisor stopped'; }" \
      | qnx_root > "$work/tank" 2>&1 &
    tank_pid=$!
    lp=QNX_LOCAL_$WEB_PORT
    up=0
    for _ in $(seq 1 30); do
      if curl -fsS -o /dev/null "http://127.0.0.1:${!lp}/"; then up=1; break; fi
      sleep 1
    done
    if [ "$up" = 1 ]; then
      echo "page answers through the tunnel; $SETTLE_S s of pump cycles before the takes"
      sleep "$SETTLE_S"
      python3 "$REPO_ROOT/scripts/video-page.py" "http://127.0.0.1:${!lp}/" "$OUT/tank-page.webm" \
        --seconds "$PAGE_S" --wait-for '#level' --click '[data-lang=en]' > "$work/page" 2>&1 &
      page_pid=$!
      sleep 4
      take tank-term "$STEPS_DIR/terminal-steps.txt" || rc=$?
      wait "$page_pid" || { rc=1; cat "$work/page"; }
      page_pid=
      cat "$work/page"
      for s in "QNX qnxqemu 8.0.0" "/dev/openplc" "plc=RUNNING" "plc_main"; do seen tank-term "$s"; done
      if curl -fsS "http://127.0.0.1:${!lp}/api/tank" | python3 -c 'import json, sys
a = json.load(sys.stdin)["advisor"]
sys.exit(0 if a and a["text"].get("en") and a["text"].get("ms") else 1)'; then
        echo "PASS the page API carries the advisor sentence in English and Malay"
      else
        echo "FAIL the page API has no advisor sentence"; checks=1
      fi
      python3 "$REPO_ROOT/scripts/video-page.py" "http://127.0.0.1:${!lp}/" "$OUT/tank-page-advisor.webm" \
        --seconds "$ADVISOR_PAGE_S" --wait-for '#level' --click '[data-lang=en]' > "$work/page" 2>&1 &
      page_pid=$!
      sleep 4
      take advisor-term "$STEPS_DIR/advisor-steps.txt" || rc=$?
      wait "$page_pid" || { rc=1; cat "$work/page"; }
      page_pid=
      cat "$work/page"
      for s in "uid=1101" "rule en: " "rule ms: " "refused (EACCES)" "plc=RUNNING"; do seen advisor-term "$s"; done
      if cast_text advisor-term | grep -F "ALLOWED" >/dev/null; then echo "FAIL advisor-term shows a write allowed"; checks=1; fi
      if curl -fsS "http://127.0.0.1:${!lp}/api/tank" | python3 -c 'import json, sys
sys.exit(0 if json.load(sys.stdin)["advisor"] is None else 1)'; then
        echo "PASS after the advisor is killed the page API reads: advisor not running"
      else
        echo "FAIL the page API still shows an advisor after the kill"; checks=1
      fi
    else
      echo "the tank page did not answer"; rc=1
    fi
    wait "$tank_pid" || rc=$?
    tank_pid=
    cat "$work/tank"
  fi
  echo
  echo "## leave the runtime restarted (an upload right after kill -9 can hang; ADR 0015), with the usual 0660 bundle"
  printf '%s\n' "openplc-ctl restart >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/usual.zip" --hold 5 --every 5 || rc=$?
  echo
  echo "## codelab pages (committed HTML), scrolled"
  for l in en ms; do
    python3 "$REPO_ROOT/scripts/video-page.py" "file://$REPO_ROOT/docs/codelab/$l/index.html" "$OUT/codelab-$l.webm" \
      --seconds 20 --scroll || rc=$?
  done
  echo
  echo "## terminal takes to mp4"
  for n in install tank-term advisor-term; do [ -f "$OUT/$n.cast" ] && { cast_to_mp4 "$n" || rc=$?; }; done
  echo
  echo "## takes (folder OPENPLC_QNX_RAKAMAN)"
  for f in install.mp4 tank-term.mp4 tank-page.webm advisor-term.mp4 tank-page-advisor.webm codelab-en.webm codelab-ms.webm; do
    if [ -s "$OUT/$f" ]; then
      d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/$f" 2>/dev/null || echo '?')
      wh=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 "$OUT/$f" 2>/dev/null || echo '?')
      echo "$f ${wh} ${d%.*} s sha256 $(sha256sum "$OUT/$f" | cut -c1-16)"
    else
      echo "FAIL $f missing"; rc=1
    fi
  done
  [ "$checks" = 0 ] || rc=1
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
