#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Two processes use /dev/openplc at the same time, 1,000 write/read cycles each, while the PLC
# program runs (scripts/qnx-resmgr-stress.sh runs this as root on the QNX target).
# Process 1 writes iw/1, process 2 writes iw/2 (the tank program reads only iw/0); each reads
# its word back, reads the pump output qx/0.0 (must be 0 or 1) and the status file.
# Plain sh: on the QSTI /bin/sh is the QNX ksh. Exits 1 on any FAIL.
#
#   sh rw2.sh [mount point, default /dev/openplc] [cycles, default 1000]
# Educational prototype, not for controlling real machinery.
D=${1:-/dev/openplc}
N=${2:-1000}
[ -r "$D/status" ] || { echo "FAIL $D/status is not there (plugin not running)"; exit 1; }
tmp=$(mktemp -d) || exit 1

# worker WORD: N cycles on iw/WORD; prints "<cycles> <errors> <mismatches>"
worker() {
  i=0; err=0; bad=0
  while [ "$i" -lt "$N" ]; do
    want=$(( (i * 37 + $1) % 65536 ))
    if ! echo "$want" > "$D/iw/$1"; then err=$((err + 1)); fi
    if read -r got < "$D/iw/$1"; then [ "$got" = "$want" ] || bad=$((bad + 1)); else err=$((err + 1)); fi
    if read -r q < "$D/qx/0.0"; then case "$q" in 0|1) ;; *) bad=$((bad + 1)) ;; esac; else err=$((err + 1)); fi
    if ! read -r _ < "$D/status"; then err=$((err + 1)); fi
    i=$((i + 1))
  done
  echo "$i $err $bad"
}

worker 1 > "$tmp/w1" & p1=$!
worker 2 > "$tmp/w2" & p2=$!
wait "$p1"; wait "$p2"
fails=0
for w in 1 2; do
  read -r cycles err bad < "$tmp/w$w"
  if [ "$cycles" = "$N" ] && [ "$err" = 0 ] && [ "$bad" = 0 ]; then
    echo "PASS process $w: $cycles cycles on iw/$w, 0 I/O errors, 0 wrong values"
  else
    echo "FAIL process $w: cycles=$cycles errors=$err wrong=$bad"; fails=$((fails + 1))
  fi
done
plc=$(grep '^plc=' "$D/status")
if [ "$plc" = "plc=RUNNING" ]; then echo "PASS plc still RUNNING after the two processes"; else echo "FAIL $plc"; fails=$((fails + 1)); fi
rm -rf "$tmp"
echo "rw2: $fails failure(s)"
[ "$fails" = 0 ]
