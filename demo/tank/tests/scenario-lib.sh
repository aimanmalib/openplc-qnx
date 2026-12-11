# shellcheck shell=sh
# SPDX-License-Identifier: GPL-3.0-only
# Shared by the tank scenarios on the QNX target (devfs-scenarios.sh, cpu-hog.sh): read the PLC
# through /dev/openplc, sample the tank once a second and judge a stretch. Sourced, not run.
# Plain sh: on the QSTI /bin/sh is the QNX ksh. Prints PASS/FAIL lines; counts FAILs in $fails.
# Settings by env: DEVFS, TANK_DIR, PYTHON, CTL, LOW/HIGH/MARGIN (level bounds), OPENPLC_QNX_CONF.
# Educational prototype, not for controlling real machinery.
D=${DEVFS:-/dev/openplc}
TANK_DIR=${TANK_DIR:-/opt/openplc-qnx/demo/tank}
PYTHON=${PYTHON:-python3}
CTL=${CTL:-openplc-ctl}
LOW=${LOW:-300}; HIGH=${HIGH:-800}; MARGIN=${MARGIN:-100}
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

# start_plant [PRIO]: plant.py --io devfs in the background (at PRIO with on -p when given);
# sets plant to its pid and stops the script when it does not start. Needs $tmp.
start_plant() {
  if [ -n "${1:-}" ]; then
    ( cd "$TANK_DIR" && exec on -p "$1" "$PYTHON" plant.py --io devfs ) > "$tmp/plant.log" 2>&1 &
  else
    ( cd "$TANK_DIR" && exec "$PYTHON" plant.py --io devfs ) > "$tmp/plant.log" 2>&1 &
  fi
  plant=$!
  sleep 2
  if kill -0 "$plant" 2>/dev/null; then ok "plant.py --io devfs started ($(head -n 1 "$tmp/plant.log"))"
  else bad "plant.py exited: $(cat "$tmp/plant.log")"; exit 1; fi
}
