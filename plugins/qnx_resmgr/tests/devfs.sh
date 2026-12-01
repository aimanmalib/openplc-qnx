#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Functional test of /dev/openplc on the QNX target, with the tank demo program RUNNING and the
# qnx_resmgr plugin enabled (scripts/qnx-resmgr.sh sets that up and runs this as root).
# Plain sh: on the QSTI /bin/sh is the QNX ksh. Prints PASS/FAIL lines and exits 1 on any FAIL.
#
#   sh devfs.sh [mount point, default /dev/openplc]
#
# The tank program: pump %QX0.0 starts below level 300 (%IW0), stops above 800 and while the
# stop input (simulated) %IX0.3 is 1; alarm %QX0.1 above 950.
# Educational prototype, not for controlling real machinery.
D=${1:-/dev/openplc}
SCAN_WAIT=${SCAN_WAIT:-1}
fails=0

ok() { echo "PASS $*"; }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }

# expect NAME WANT ACTUAL
expect() {
  if [ "$3" = "$2" ]; then ok "$1 ($3)"; else bad "$1: want '$2', got '$3'"; fi
}

# refused NAME ERRTEXT COMMAND: COMMAND must fail and its message must name ERRTEXT
refused() {
  out=$( (eval "$3") 2>&1 )
  rc=$?
  case "$out" in
    *"$2"*) [ "$rc" != 0 ] && { ok "$1 -> $2"; return; } ;;
  esac
  bad "$1: want '$2', got rc=$rc '$out'"
}

val() { read -r v < "$1" && echo "$v"; }
status_key() { while IFS='=' read -r k v; do [ "$k" = "$1" ] && echo "$v"; done < "$D/status"; }

echo "## namespace"
expect "ls $D" "iw ix qw qx status" "$(ls "$D" | tr '\n' ' ' | sed 's/ $//')"
expect "plugin in status" "running" "$(status_key plugin)"
expect "plc in status" "RUNNING" "$(status_key plc)"
ixb=$(status_key ix_bytes)
expect "ix entries = ix_bytes * 8" "$((ixb * 8))" "$(ls "$D/ix" | wc -l | tr -d ' ')"
expect "qw entries = qw_words" "$(status_key qw_words)" "$(ls "$D/qw" | wc -l | tr -d ' ')"
c1=$(status_key cycles)
sleep "$SCAN_WAIT"
c2=$(status_key cycles)
if [ "$c2" -gt "$c1" ]; then ok "scan cycles counted ($c1 -> $c2)"; else bad "cycles did not grow ($c1 -> $c2)"; fi

echo "## inputs written through $D reach the program, outputs come back"
echo 0 > "$D/ix/0.3"
echo 100 > "$D/iw/0"
sleep "$SCAN_WAIT"
expect "iw/0 reads back" "100" "$(val "$D/iw/0")"
expect "level 100: pump qx/0.0" "1" "$(val "$D/qx/0.0")"
echo 900 > "$D/iw/0"
sleep "$SCAN_WAIT"
expect "level 900: pump qx/0.0" "0" "$(val "$D/qx/0.0")"
expect "level 900: alarm qx/0.1" "0" "$(val "$D/qx/0.1")"
echo 980 > "$D/iw/0"
sleep "$SCAN_WAIT"
expect "level 980: alarm qx/0.1" "1" "$(val "$D/qx/0.1")"
echo 100 > "$D/iw/0"
sleep "$SCAN_WAIT"
expect "level 100 again: pump qx/0.0" "1" "$(val "$D/qx/0.0")"
echo 1 > "$D/ix/0.3"
sleep "$SCAN_WAIT"
expect "stop input (simulated) ix/0.3 = 1: pump qx/0.0" "0" "$(val "$D/qx/0.0")"
echo 0 > "$D/ix/0.3"
sleep "$SCAN_WAIT"
expect "stop input back to 0: pump qx/0.0" "1" "$(val "$D/qx/0.0")"

echo "## errors"
refused "read ix/$ixb.0 (byte out of range)" "No such file" "cat $D/ix/$ixb.0"
refused "read ix/0.8 (bit 8)" "No such file" "cat $D/ix/0.8"
refused "read $D/nothing" "No such file" "cat $D/nothing"
refused "write 2 to ix/0.1" "Invalid argument" "echo 2 > $D/ix/0.1"
refused "write 70000 to iw/1" "Invalid argument" "echo 70000 > $D/iw/1"
refused "write abc to iw/1" "Invalid argument" "echo abc > $D/iw/1"
refused "write qx/0.0 (output)" "Permission denied" "echo 1 > $D/qx/0.0"
refused "write status" "Permission denied" "echo x > $D/status"
expect "plc after the error cases" "RUNNING" "$(status_key plc)"

echo "devfs: $fails failure(s)"
[ "$fails" = 0 ]
