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
# The loaded stretch is hog_watch.py: it starts the hog and needs no pipe while it runs. Each hog
# ends by itself after HOG_S, so a lost SSH session cannot leave the target loaded.
#
# Settings by env (scenario-lib.sh has the rest): HOG_PRIO, HOG_N (default: one per CPU), HOG_S,
# OBS_PRIO, NORMAL_S, SAMPLE_S, WEB_WAIT_S, RESMGR_CONF, TRACE_KEV, TRACE_S, TRACE_ARGS,
# HOG_RECORD (a file: each /dev/openplc reading under the hog, JSON Lines, for the video and the replay),
# STATS_TOKEN (a REST bearer token: late-scan counts from the runtime, scan_stats.py). Prints
# PASS/FAIL/INFO lines, states only, no times (QDL 4.6(i)); exits 1 on any FAIL.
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

# stats: "SCANS LATE" from the runtime's own scan counter (scan_stats.py, ADR 0050); empty when
# STATS_TOKEN is not set or the REST server did not answer. late LABEL BEFORE AFTER: one INFO line
# "late scans: N of M" for the stretch between two readings, a FAIL when either reading is missing.
stats() { [ -n "${STATS_TOKEN:-}" ] && "$PYTHON" "${0%/*}/scan_stats.py" read --port "$OPENPLC_HTTPS_PORT" 2>>"$tmp/stats.err"; }
late() {
  [ -n "${STATS_TOKEN:-}" ] || return 0
  if n=$("$PYTHON" "${0%/*}/scan_stats.py" diff "$2" "$3" 2>>"$tmp/stats.err"); then
    echo "INFO $1: late scans: $n (the runtime's own scan counter; a late scan ended after its next cycle was due)"
  else bad "$1: no late-scan count: $(tail -n 1 "$tmp/stats.err")"; fi
}

tmp=$(mktemp -d) || exit 1
plant=
finish() {
  [ -n "$plant" ] && kill "$plant" 2>/dev/null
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
s0=$(stats)
sample "$NORMAL_S"; regulates "before the hog"
s1=$(stats)
late "before the hog" "$s0" "$s1"

echo "## $HOG_N busy process(es) at priority $HOG_PRIO, one per CPU"
# TRACE_KEV set (scripts/qnx-load-trace.sh): a kernel trace of the loaded stretch, in limited mode
# (TRACE_ARGS: no kernel-call or interrupt classes), at this script's priority so the hog cannot
# starve it. Its output goes to a file: no pipe while the hog runs.
tpid=
if [ -n "${TRACE_KEV:-}" ]; then
  rm -f "$TRACE_KEV"
  # shellcheck disable=SC2086  # TRACE_ARGS is a list of options
  tracelogger -s "${TRACE_S:-$SAMPLE_S}" ${TRACE_ARGS:--F 1 -F 2} -f "$TRACE_KEV" > "$tmp/trace.out" 2>&1 &
  tpid=$!
fi
# hog_watch.py: the loaded stretch without pipes (the pipe manager runs at 10 and stalls too)
"$PYTHON" "${0%/*}/hog_watch.py" --prio "$HOG_PRIO" --n "$HOG_N" --seconds "$HOG_S" --sample "$SAMPLE_S" \
  --web-wait "$WEB_WAIT_S" --port "$OPENPLC_HTTPS_PORT" --devfs "$D" --wd-state "$st" --tmp "$tmp" \
  --low "$LOW" --high "$HIGH" --margin "$MARGIN" --python "$PYTHON" ${HOG_RECORD:+--record "$HOG_RECORD"} \
  || fails=$((fails + 1))
if [ -n "$tpid" ]; then
  if wait "$tpid" && [ -s "$TRACE_KEV" ]; then ok "tracelogger wrote a kernel trace of the loaded stretch"
  else bad "tracelogger: $(tail -n 2 "$tmp/trace.out")"; fi
  chmod 644 "$TRACE_KEV" 2>/dev/null
fi

echo "## after the hog"
i=0; got=none
while [ "$i" -lt 10 ] && [ "$got" = none ]; do got=$(web); i=$((i + 1)); done
if [ "$got" = answer ]; then ok "the REST server answers again"; else bad "the REST server did not come back"; fi
# the REST server gets no CPU under the hog, so the second reading waits for it to answer again
s2=$(stats)
late "under the hog" "$s1" "$s2"
sample "$NORMAL_S"; regulates "after the hog"
if [ "$(field state)" = armed ] && [ "$(field trips)" = "$t1" ]; then ok "watchdog armed, no trip in the whole run"
else bad "watchdog state '$(field state)', trips $t1 -> $(field trips)"; fi
ws2=$(cat "$OPENPLC_STATE_DIR/webserver.pid" 2>/dev/null)
# "answers again" alone would pass after slm restarted a crashed REST server: compare the pid too.
if [ -n "$ws" ] && [ "$ws2" = "$ws" ] && kill -0 "$ws" 2>/dev/null; then ok "the REST server ran through the whole run (same pid, no restart)"
else bad "the REST server was restarted during the run (pid $ws -> ${ws2:-none})"; fi
if kill -0 "$plant" 2>/dev/null; then ok "plant.py ran through the whole run"; else bad "plant.py stopped: $(tail -n 3 "$tmp/plant.log")"; fi
echo "cpu hog: $fails failure(s)"
[ "$fails" = 0 ]
