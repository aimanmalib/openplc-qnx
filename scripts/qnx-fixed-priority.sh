#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# What _NTO_CHF_FIXED_PRIORITY does on the QNX target (ADR 0056): build
# port/qnx/tests/fixed_priority.c on the target with its compiler, run it as the login user (not
# root), and write results/qnx/fixed-priority.log with the standard header. Two runs: the test's
# defaults (server 10, clients 30 and 5) and the shipped /dev/openplc layout (server at
# service_priority from plugins/qnx_resmgr/qnx_resmgr.json, a client at the tank's observer and
# plant priority, a client at the CPU hog's priority from demo/tank/tests/cpu-hog.sh).
#
#   scripts/qnx-fixed-priority.sh
#
# Priorities only, no times (QDL 4.6(i)). Settings by env: OBS_PRIO (30), HOG_PRIO (12).
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
OBS_PRIO=${OBS_PRIO:-30}; HOG_PRIO=${HOG_PRIO:-12}
src=$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr_dev.c
svc=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["service_priority"])' \
  "$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr.json")
grep -q 'ChannelCreate(.*_NTO_CHF_FIXED_PRIORITY' "$src" \
  || die "plugins/qnx_resmgr/qnx_resmgr_dev.c no longer creates its channel with _NTO_CHF_FIXED_PRIORITY"

qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/fixed-priority.log
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

target_part() {
  echo "CC='$OPENPLC_CC'; W='$1'; export CC W"
  cat <<R
c() { echo "> \$*"; sh -c "\$*" 2>&1; }
c 'id -un'
c '\$CC -Wall -Wextra -Werror -o "\$W/fixed_priority" "\$W/fixed_priority.c" -lpthread'
echo
echo "## test defaults"
"\$W/fixed_priority"
echo
echo "## the /dev/openplc layout: service $svc, observer and plant $OBS_PRIO, CPU hog $HOG_PRIO"
"\$W/fixed_priority" $svc $OBS_PRIO $HOG_PRIO
rm -rf "\$W"
R
}

{
  qnx_log_header
  echo "# _NTO_CHF_FIXED_PRIORITY on the receiving thread: port/qnx/tests/fixed_priority.c (ADR 0056)."
  echo "# The login user, not root. Priorities only, no times. Educational prototype, not for controlling real machinery."
  echo "INFO plugins/qnx_resmgr/qnx_resmgr_dev.c creates the /dev/openplc channel with _NTO_CHF_FIXED_PRIORITY"
  w=$(qnx_ssh 'mktemp -d' | tr -d '\r') || die "could not make a work directory on the target"
  qnx_ssh "cat > '$w/fixed_priority.c'" < "$REPO_ROOT/port/qnx/tests/fixed_priority.c" \
    || die "could not copy fixed_priority.c to the target"
  target_part "$w" | qnx_ssh 'sh -s' || true
} 2>&1 | tr -d '\r' | grep -v '^result: ' > "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{ cat "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
cat "$log"
[ "$fail" = 0 ] && [ "$pass" = 8 ]
