#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# The tank demo on the QNX target through /dev/openplc, and three resilience scenarios.
# scripts/qnx-resmgr-stress.sh runs this as root, with the tank program RUNNING and the
# qnx_resmgr plugin enabled. Plain sh: on the QSTI /bin/sh is the QNX ksh.
#
#   normal    plant.py --io devfs runs; the PLC switches the pump on and off and keeps the level
#             between its thresholds (the program: pump on below 300, off above 800, alarm above 950)
#   (c)       echo 1 > /dev/openplc/ix/0.3: the stop input (simulated) holds the pump off; back to 0
#             and the PLC runs the pump again
#   (b)       LOAD_N busy loops (default 4) at a low priority; the tank keeps regulating
#   (a)       kill -9 of the REST server; the supervisor restarts it and the tank regulates again
#
# Settings by env: DEVFS, TANK_DIR, PYTHON, CTL, LOW/HIGH/MARGIN (level bounds), LOAD_PRIO,
# LOAD_N, NORMAL_S, RESTART_S. Prints PASS/FAIL/INFO lines and exits 1 on any FAIL.
# Educational prototype, not for controlling real machinery.
LOAD_PRIO=${LOAD_PRIO:-5}; LOAD_N=${LOAD_N:-4}
NORMAL_S=${NORMAL_S:-40}; RESTART_S=${RESTART_S:-120}
# shellcheck source=demo/tank/tests/scenario-lib.sh
. "${0%/*}/scenario-lib.sh"

tmp=$(mktemp -d) || exit 1
loads=; plant=
finish() {
  for p in $loads $plant; do kill "$p" 2>/dev/null; done
  echo 0 > "$D/ix/0.3" 2>/dev/null
  rm -rf "$tmp"
}
trap finish EXIT

echo "## tank: plant.py --io devfs on the target"
echo 0 > "$D/ix/0.3"
start_plant
sample "$NORMAL_S"; regulates "normal"

echo "## (c) stop input (simulated): echo 1 > $D/ix/0.3"
echo 1 > "$D/ix/0.3"
sleep 1
sample 10
if [ "$on" = 0 ]; then ok "(c) pump qx/0.0 stayed 0 while ix/0.3 = 1"; else bad "(c) pump on in $on samples while stopped"; fi
if [ "$last" -lt "$first" ] || [ "$last" = 0 ]; then ok "(c) level fell ($first -> $last)"; else bad "(c) level did not fall ($first -> $last)"; fi
echo 0 > "$D/ix/0.3"
sample 15
if [ "$on" -gt 0 ]; then ok "(c) ix/0.3 back to 0: the PLC ran the pump again"; else bad "(c) pump stayed off after ix/0.3 = 0"; fi

echo "## (b) $LOAD_N busy loops at priority $LOAD_PRIO (the PLC core runs SCHED_FIFO above them)"
n=0
while [ "$n" -lt "$LOAD_N" ]; do on -p "$LOAD_PRIO" sh -c 'while :; do :; done' & loads="$loads $!"; n=$((n + 1)); done
sleep 1
running=0; for p in $loads; do kill -0 "$p" 2>/dev/null && running=$((running + 1)); done
echo "INFO busy loops running: $running"
c1=$(cycles); sample 30; c2=$(cycles)
regulates "(b) under load"
if [ "$c2" -gt "$c1" ]; then ok "(b) scan cycles counted under load (the count grew)"; else bad "(b) cycles did not grow"; fi
for p in $loads; do kill "$p" 2>/dev/null; done; loads=

echo "## (a) kill -9 of the REST server"
old=$(cat "$OPENPLC_STATE_DIR/webserver.pid")
core1=$(core)
echo "INFO REST server pid $old, PLC core plc_main pid(s) $core1"
kill -9 "$old"
sleep 2
echo "INFO 2 s after kill -9 $old: $D/status plc=$(plc)"
i=0; new=
while [ "$i" -lt "$RESTART_S" ]; do
  new=$(cat "$OPENPLC_STATE_DIR/webserver.pid" 2>/dev/null)
  [ -n "$new" ] && [ "$new" != "$old" ] && "$CTL" status > /dev/null 2>&1 && break
  sleep 1; i=$((i + 1))
done
if [ "$i" -lt "$RESTART_S" ]; then ok "(a) supervisor restarted the REST server (pid $old -> $new) and it answers"
else bad "(a) REST server not back within $RESTART_S s: $("$CTL" status 2>&1)"; fi
i=0
while [ "$i" -lt "$RESTART_S" ] && [ "$(plc)" != RUNNING ]; do sleep 1; i=$((i + 1)); done
if [ "$(plc)" = RUNNING ]; then ok "(a) $D/status plc=RUNNING after the restart"; else bad "(a) plc=$(plc) after the restart"; fi
core2=$(core)
if [ -n "$core1" ] && [ "$core2" = "$core1" ]; then ok "(a) one PLC core, the same process before and after (plc_main $core2)"
else bad "(a) plc_main before '$core1', after '$core2'"; fi
sample "$NORMAL_S"; regulates "(a) after the restart"

if kill -0 "$plant" 2>/dev/null; then ok "plant.py ran through every scenario"; else bad "plant.py stopped: $(tail -n 3 "$tmp/plant.log")"; fi
echo "scenarios: $fails failure(s)"
[ "$fails" = 0 ]
