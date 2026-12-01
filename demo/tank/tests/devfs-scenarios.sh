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
D=${DEVFS:-/dev/openplc}
TANK_DIR=${TANK_DIR:-/opt/openplc-qnx/demo/tank}
PYTHON=${PYTHON:-python3}
CTL=${CTL:-openplc-ctl}
LOW=${LOW:-300}; HIGH=${HIGH:-800}; MARGIN=${MARGIN:-100}
LOAD_PRIO=${LOAD_PRIO:-5}; LOAD_N=${LOAD_N:-4}
NORMAL_S=${NORMAL_S:-40}; RESTART_S=${RESTART_S:-120}
CONF=${OPENPLC_QNX_CONF:-/etc/openplc-qnx.conf}
. "$CONF"
fails=0
ok() { echo "PASS $*"; }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }
val() { v=; read -r v < "$D/$1" 2>/dev/null; echo "${v:-?}"; }
plc() { s=; while IFS='=' read -r k v; do [ "$k" = plc ] && s=$v; done < "$D/status" 2>/dev/null; echo "${s:-?}"; }
# core: the pid(s) of plc_main, the PLC core (QNX pidin)
core() { pidin -f an 2>/dev/null | while read -r p n; do case "$n" in *plc_main) printf '%s ' "$p" ;; esac; done; }
cycles() { s=0; while IFS='=' read -r k v; do [ "$k" = cycles ] && s=$v; done < "$D/status" 2>/dev/null; echo "$s"; }

# sample S: one look per second for S seconds; sets on, off, lmin, lmax, alarm, notrun, first, last
sample() {
  on=0; off=0; alarm=0; notrun=0; lmin=99999; lmax=-1; first=; i=0
  while [ "$i" -lt "$1" ]; do
    l=$(val iw/0); p=$(val qx/0.0); a=$(val qx/0.1)
    [ "$(plc)" = RUNNING ] || notrun=$((notrun + 1))
    case "$l" in *[!0-9]*|'') ;; *)
      [ -z "$first" ] && first=$l
      last=$l; [ "$l" -lt "$lmin" ] && lmin=$l; [ "$l" -gt "$lmax" ] && lmax=$l ;;
    esac
    [ "$p" = 1 ] && on=$((on + 1)); [ "$p" = 0 ] && off=$((off + 1)); [ "$a" = 1 ] && alarm=$((alarm + 1))
    sleep 1; i=$((i + 1))
  done
}

# regulates NAME: the checks of a normal stretch
regulates() {
  if [ "$on" -gt 0 ] && [ "$off" -gt 0 ]; then ok "$1: pump seen on and off"; else bad "$1: pump on=$on off=$off samples"; fi
  if [ "$lmin" -ge $((LOW - MARGIN)) ] && [ "$lmax" -le $((HIGH + MARGIN)) ]; then
    ok "$1: level stayed in $((LOW - MARGIN))..$((HIGH + MARGIN)) ($lmin..$lmax)"
  else bad "$1: level $lmin..$lmax outside $((LOW - MARGIN))..$((HIGH + MARGIN))"; fi
  if [ "$alarm" = 0 ]; then ok "$1: alarm qx/0.1 stayed 0"; else bad "$1: alarm seen"; fi
  if [ "$notrun" = 0 ]; then ok "$1: plc RUNNING throughout"; else bad "$1: plc not RUNNING in $notrun samples"; fi
}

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
( cd "$TANK_DIR" && exec "$PYTHON" plant.py --io devfs ) > "$tmp/plant.log" 2>&1 &
plant=$!
sleep 2
if kill -0 "$plant" 2>/dev/null; then ok "plant.py --io devfs started ($(head -n 1 "$tmp/plant.log"))"; else bad "plant.py exited: $(cat "$tmp/plant.log")"; exit 1; fi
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
