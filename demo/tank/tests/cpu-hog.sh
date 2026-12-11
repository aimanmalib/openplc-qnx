#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# A CPU hog above the web server, on the QNX target (ADR 0045). One busy process per CPU at
# HOG_PRIO: above the REST server (10), below the /dev/openplc service thread (service_priority in
# qnx_resmgr.json), the disk driver's workers (15), io-sock (21) and the PLC's SCHED_FIFO task and
# watchdog threads. While it runs, the web server gets no CPU and does not answer; the tank must
# still regulate through /dev/openplc, the scan count must grow and the heartbeat watchdog must
# stay armed with no trip. scripts/qnx-cpuhog.sh runs this as root, with the tank program RUNNING
# and the qnx_resmgr plugin on.
#
# This script and plant.py (the simulated tank, standing in for the physical process) run at
# OBS_PRIO, above the hog: the plant and the observer are not what is under test.
# Each hog ends by itself after HOG_S, so a lost SSH session cannot leave the target loaded. Each hog
# writes its own pid: on the QSTI, $! after `on -p ... &` is not always the pid of the program.
#
# Settings by env (scenario-lib.sh has the rest): HOG_PRIO, HOG_N (default: one per CPU), HOG_S,
# OBS_PRIO, NORMAL_S, SAMPLE_S, WEB_WAIT_S, RESMGR_CONF. Prints PASS/FAIL/INFO lines, states only, no times
# (QDL 4.6(i)); exits 1 on any FAIL.
# Educational prototype, not for controlling real machinery.
HOG_PRIO=${HOG_PRIO:-12}; HOG_S=${HOG_S:-60}; OBS_PRIO=${OBS_PRIO:-30}
NORMAL_S=${NORMAL_S:-30}; SAMPLE_S=${SAMPLE_S:-40}; WEB_WAIT_S=${WEB_WAIT_S:-5}
# shellcheck source=demo/tank/tests/scenario-lib.sh
. "${0%/*}/scenario-lib.sh"
HOG_N=${HOG_N:-$(pidin info | grep -c '^Processor')}
st=$OPENPLC_WD_STATE_DIR/state.json
RESMGR_CONF=${RESMGR_CONF:-${TANK_DIR%/demo/tank}/plugins/qnx_resmgr/qnx_resmgr.json}

# prio PID: the priority of the first thread of PID, digits only
prio() { pidin -p "$1" -f p 2>/dev/null | sed -n '2s/[^0-9]//gp'; }
# run the whole scenario at OBS_PRIO (children inherit it)
if [ "$(prio $$)" != "$OBS_PRIO" ]; then exec on -p "$OBS_PRIO" sh "$0" "$@"; fi
# field KEY: one key of the watchdog's state file
field() { "$PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$st" "$1" 2>/dev/null; }
# web: "answer" when the REST server answers HTTPS (any status), "none" when it does not
web() {
  "$PYTHON" - "$OPENPLC_HTTPS_PORT" "$WEB_WAIT_S" <<'PY' 2>/dev/null || echo none
import ssl, sys, urllib.error, urllib.request
try:
    urllib.request.urlopen("https://127.0.0.1:%s/" % sys.argv[1], timeout=float(sys.argv[2]),
                           context=ssl._create_unverified_context())
    print("answer")
except urllib.error.HTTPError:
    print("answer")
except Exception:
    print("none")
PY
}
hogs_at() { n=0; for h in $hogs; do kill -0 "$h" 2>/dev/null && [ "$(prio "$h")" = "$1" ] && n=$((n + 1)); done; echo "$n"; }

tmp=$(mktemp -d) || exit 1
hogs=; plant=
finish() {
  for p in $hogs $plant; do kill "$p" 2>/dev/null; done
  echo 0 > "$D/ix/0.3" 2>/dev/null
  rm -rf "$tmp"
}
trap finish EXIT

echo "## before the hog"
ws=$(cat "$OPENPLC_STATE_DIR/webserver.pid" 2>/dev/null)
wsp=$(prio "$ws")
echo "INFO REST server pid $ws at priority $wsp; this observer at priority $(prio $$); $HOG_N CPU(s)"
svc=$("$PYTHON" -c 'import json, sys; print(json.load(open(sys.argv[1]))["service_priority"])' "$RESMGR_CONF" 2>/dev/null)
c=$(core); c=${c%% *}
if [ -n "$svc" ] && pidin -p "$c" -f p 2>/dev/null | grep -q "^ *${svc}r"; then
  ok "plc_main runs the /dev/openplc service thread at its fixed priority $svc"
else bad "no plc_main thread at service_priority '$svc'"; fi
if [ -n "$wsp" ] && [ -n "$svc" ] && [ "$HOG_PRIO" -gt "$wsp" ] && [ "$HOG_PRIO" -lt "$svc" ] && [ "$OBS_PRIO" -gt "$HOG_PRIO" ]; then
  ok "hog priority $HOG_PRIO is above the REST server ($wsp), below the /dev/openplc service ($svc), the observer and plant ($OBS_PRIO)"
else bad "priorities: REST server '$wsp', service '$svc', hog $HOG_PRIO, observer $OBS_PRIO"; fi
if [ "$(web)" = answer ]; then ok "the REST server answers HTTPS"; else bad "the REST server does not answer before the hog"; fi
t1=$(field trips)
if [ "$(field state)" = armed ]; then ok "watchdog armed"; else bad "watchdog state '$(field state)' before the hog"; fi
echo 0 > "$D/ix/0.3"
start_plant "$OBS_PRIO"
sample "$NORMAL_S"; regulates "before the hog"

echo "## $HOG_N busy process(es) at priority $HOG_PRIO, one per CPU"
n=0
while [ "$n" -lt "$HOG_N" ]; do
  on -p "$HOG_PRIO" "$PYTHON" -c 'import os, sys, time
open(sys.argv[2], "w").write(str(os.getpid()))
end = time.monotonic() + float(sys.argv[1])
while time.monotonic() < end:
    pass' "$HOG_S" "$tmp/hog.$n" &
  n=$((n + 1))
done
sleep 1
for f in "$tmp"/hog.*; do [ -f "$f" ] && hogs="$hogs $(cat "$f")"; done
if [ "$(hogs_at "$HOG_PRIO")" = "$HOG_N" ]; then ok "$HOG_N hog(s) running at priority $HOG_PRIO"
else bad "only $(hogs_at "$HOG_PRIO") of $HOG_N hog(s) running at priority $HOG_PRIO"; fi
if [ "$(web)" = none ]; then ok "the REST server gets no CPU: no HTTPS answer while the hog runs"
else bad "the REST server still answered: the hog does not cover every CPU"; fi
c1=$(cycles); sample "$SAMPLE_S"; c2=$(cycles)
regulates "under the hog"
if [ "$c2" -gt "$c1" ]; then ok "scan cycles counted under the hog (the count grew)"; else bad "cycles did not grow under the hog"; fi
if [ "$(hogs_at "$HOG_PRIO")" = "$HOG_N" ]; then ok "the hog still ran when the sample ended"
else bad "the hog ended before the sample did (raise HOG_S)"; fi
if [ "$(field state)" = armed ] && [ "$(field trips)" = "$t1" ]; then ok "watchdog stayed armed, no trip under the hog"
else bad "watchdog state '$(field state)', trips $t1 -> $(field trips)"; fi

echo "## after the hog"
i=0; while [ "$i" -lt "$HOG_S" ] && [ "$(hogs_at "$HOG_PRIO")" != 0 ]; do sleep 1; i=$((i + 1)); done; hogs=
i=0; got=none
while [ "$i" -lt 10 ] && [ "$got" = none ]; do got=$(web); i=$((i + 1)); done
if [ "$got" = answer ]; then ok "the REST server answers again"; else bad "the REST server did not come back"; fi
sample "$NORMAL_S"; regulates "after the hog"
if [ "$(field state)" = armed ] && [ "$(field trips)" = "$t1" ]; then ok "watchdog armed, no trip in the whole run"
else bad "watchdog state '$(field state)', trips $t1 -> $(field trips)"; fi
if kill -0 "$plant" 2>/dev/null; then ok "plant.py ran through the whole run"; else bad "plant.py stopped: $(tail -n 3 "$tmp/plant.log")"; fi
echo "cpu hog: $fails failure(s)"
[ "$fails" = 0 ]
