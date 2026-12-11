#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# io_notify test of /dev/openplc on the QNX target (ADR 0043), with the tank program RUNNING on
# devfs I/O (scripts/qnx-resmgr.sh sets that up and runs this as root after devfs.sh).
# Plain sh: on the QSTI /bin/sh is the QNX ksh. Prints PASS/FAIL lines, exits 1 on any FAIL.
#
#   sh notify.sh <notify client> [mount point, default /dev/openplc]
#
# The client (tests/notify.c) prints "start V", then "ready V" (exit 0) or "timeout" (exit 3).
# Waits are bounded by fixed timeouts; nothing here measures or prints a time.
# Tank program: pump %QX0.0 on below level 300 (%IW0), off above 800 or while %IX0.3 is 1.
# Educational prototype, not for controlling real machinery.
N=$1
D=${2:-/dev/openplc}
WAIT_S=${WAIT_S:-5}
QUIET_S=${QUIET_S:-2}
SCAN_WAIT=${SCAN_WAIT:-1}
fails=0
passes=0

ok() { echo "PASS $*"; passes=$((passes + 1)); }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }

# expect NAME WANT_LAST_LINE OUTPUT
expect() {
  last=$(printf '%s\n' "$3" | tail -n 1)
  if [ "$last" = "$2" ]; then ok "$1 ($last)"; else bad "$1: want '$2', got '$(echo "$3" | tr '\n' ' ')'"; fi
}

# later CMD: run CMD once the waiting client has armed (it has printed "start")
later() { (sleep "$SCAN_WAIT"; eval "$1") & }

[ -x "$N" ] || { echo "FAIL no notify client at $N"; exit 1; }

echo "## setup: level 100, stop input 0 -> pump on"
echo 0 > "$D/ix/0.3"
echo 100 > "$D/iw/0"
sleep "$SCAN_WAIT"
read -r pump < "$D/qx/0.0"
[ "$pump" = 1 ] && ok "pump qx/0.0 on before the notify cases" || bad "pump not on: '$pump'"

echo "## select()"
expect "select on ix/0.3, nobody writes: waits until its timeout" "timeout" "$("$N" select "$D/ix/0.3" "$QUIET_S")"
later "echo 1 > $D/ix/0.3"
expect "select on ix/0.3 wakes when a client writes 1" "ready 1" "$("$N" select "$D/ix/0.3" "$WAIT_S")"
later "echo 1 > $D/ix/0.3"
expect "writing the same value again does not wake select" "timeout" "$("$N" select "$D/ix/0.3" "$QUIET_S")"
later "echo 0 > $D/ix/0.3"
expect "select on qx/0.0 (output) wakes when the scan cycle starts the pump again" "ready 1" "$("$N" select "$D/qx/0.0" "$WAIT_S")"
later "echo 900 > $D/iw/0"
expect "select on qx/0.0 wakes when the program stops the pump (level 900)" "ready 0" "$("$N" select "$D/qx/0.0" "$WAIT_S")"
expect "select on status is ready at once (regular-file rule)" "ready plugin=running" "$("$N" select "$D/status" "$QUIET_S")"

echo "## ionotify() pulse"
later "echo 500 > $D/iw/0"
expect "pulse on iw/0 when a client writes 500 (pump stays off)" "ready 500" "$("$N" pulse "$D/iw/0" "$WAIT_S")"
later "echo 100 > $D/iw/0"
expect "pulse on qx/0.0 when the program starts the pump (level 100)" "ready 1" "$("$N" pulse "$D/qx/0.0" "$WAIT_S")"
expect "pulse on qw/0, no change: waits until its timeout" "timeout" "$("$N" pulse "$D/qw/0" "$QUIET_S")"

echo "## armed clients that close are removed"
i=0
while [ "$i" -lt 25 ]; do "$N" pulse "$D/ix/0.3" 0 >/dev/null; i=$((i + 1)); done
later "echo 1 > $D/ix/0.3"
expect "after 25 armed opens closed unfired, a new pulse still wakes" "ready 1" "$("$N" pulse "$D/ix/0.3" "$WAIT_S")"
echo 0 > "$D/ix/0.3"
wait

echo "notify: $passes PASS, $fails FAIL"
[ "$fails" = 0 ]
