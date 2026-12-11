#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# The lab checker on the QNX target (ADR 0044). scripts/qnx-lab-check.sh runs this as root, with the
# tank program RUNNING through /dev/openplc and no plant simulator running. Plain sh (QNX ksh).
#
#   english   openplc-ctl check tank: every step PASS, exit 0
#   malay     openplc-ctl check tank --lang ms: every step LULUS, exit 0
#   wrong     a copy of the lab file whose step 3 wants the pump off: that step FAILs with want/got,
#             the rest pass, exit 1 (the checker does not pass whatever it is given)
#   writer    the plant simulator writes the level while the checker runs: FAIL that names plant.py,
#             exit 1; after the plant stops the check passes again and the PLC is still RUNNING
#
# Settings by env: DEVFS, TANK_DIR, PYTHON. PASS/FAIL/INFO lines; exit 1 on any FAIL. No timing figures.
# Educational prototype, not for controlling real machinery.
D=${DEVFS:-/dev/openplc}
TANK_DIR=${TANK_DIR:-/opt/openplc-qnx/demo/tank}
PYTHON=${PYTHON:-python3}
fails=0
ok() { echo "PASS $*"; }
bad() { echo "FAIL $*"; fails=$((fails + 1)); }
plc() { s=; while IFS='=' read -r k v; do [ "$k" = plc ] && s=$v; done < "$D/status" 2>/dev/null; echo "${s:-?}"; }
steps=$(grep -c '^\[\[step\]\]' "$TANK_DIR/check.toml")
tmp=$(mktemp -d)
plant=
finish() { [ -n "$plant" ] && kill "$plant" 2>/dev/null; rm -rf "$tmp"; }
trap finish EXIT
# check ARGS: openplc-ctl check, output indented into the log and kept in $tmp/out
check() { openplc-ctl check "$@" > "$tmp/out" 2>&1; rc=$?; sed 's/^/  /' "$tmp/out"; return 0; }
count() { grep -c "$1" "$tmp/out"; }

echo "## setup"
[ "$(plc)" = RUNNING ] && ok "plc RUNNING before the checks" || bad "plc is $(plc)"
echo "INFO lab file $TANK_DIR/check.toml: $steps steps"

echo "## english: openplc-ctl check tank"
check tank
[ "$rc" = 0 ] && ok "check exit 0" || bad "check exit $rc"
[ "$(count '^PASS step ')" = "$steps" ] && ok "$steps of $steps steps PASS" || bad "PASS steps: $(count '^PASS step ')"
grep -q '^FAIL' "$tmp/out" && bad "a FAIL line" || ok "no FAIL line"

echo "## malay: openplc-ctl check tank --lang ms"
check tank --lang ms
[ "$rc" = 0 ] && ok "check exit 0" || bad "check exit $rc"
[ "$(count '^LULUS langkah ')" = "$steps" ] && ok "$steps of $steps steps LULUS" || bad "LULUS steps: $(count '^LULUS langkah ')"

echo "## wrong: a lab file whose step 3 wants the pump off (the program is right, the lab file is not)"
awk '!d && /^expect = \{ pump = 1, alarm = 0 \}/ { sub(/pump = 1/, "pump = 0"); d = 1 } { print }' \
  "$TANK_DIR/check.toml" > "$tmp/wrong.toml"
check "$tmp/wrong.toml"
[ "$rc" = 1 ] && ok "check exit 1" || bad "check exit $rc"
grep -q '^FAIL step 3/.*want pump=0 alarm=0, got pump=1 alarm=0$' "$tmp/out" \
  && ok "step 3 FAIL shows want and got" || bad "no want/got FAIL on step 3"
[ "$(count '^PASS step ')" = "$((steps - 1))" ] && ok "the other $((steps - 1)) steps PASS" \
  || bad "PASS steps: $(count '^PASS step ')"

echo "## writer: plant.py --io devfs writes the level while the checker runs"
( cd "$TANK_DIR" && exec "$PYTHON" plant.py --io devfs ) > "$tmp/plant.log" 2>&1 &
plant=$!
sleep 3
kill -0 "$plant" 2>/dev/null && ok "plant.py --io devfs started" || bad "plant.py exited: $(cat "$tmp/plant.log")"
check tank
[ "$rc" = 1 ] && ok "check exit 1" || bad "check exit $rc"
grep -q '^FAIL step .*plant.py' "$tmp/out" && ok "the FAIL names plant.py, not the program" || bad "plant.py not named"
kill "$plant" 2>/dev/null; wait "$plant" 2>/dev/null; plant=
echo "INFO plant.py stopped"
check tank
[ "$rc" = 0 ] && ok "check exit 0 again once the plant stopped" || bad "check exit $rc"
[ "$(plc)" = RUNNING ] && ok "plc RUNNING after the checks" || bad "plc is $(plc)"

echo "## summary: fails=$fails"
[ "$fails" = 0 ]
