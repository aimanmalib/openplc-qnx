#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# T4 soak run: sample the service on the QNX target at a fixed interval and record whether
# it stayed RUNNING with no watchdog fault. The log keeps states only; no timing figures are
# measured or published (PRD M1).
#
#   scripts/soak.sh [duration-s] [interval-s] [log-name]   defaults: 1800 10 T4
#
# Log name '-' prints the samples to stdout without a header (scripts/qnx-t4.sh folds them into
# its own log). Exit 0 when every sample saw the service started, the same plc_main process as the
# first sample (no restart), and no watchdog_fault marker file.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

duration=${1:-1800}
interval=${2:-10}
name=${3:-T4}
case "$duration$interval" in *[!0-9]*) die "duration and interval are whole seconds" ;; esac
[ "$interval" -gt 0 ] || die "interval must be at least 1 second"
case "$name" in -) ;; *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
if [ "$name" = - ]; then log=/dev/stdout; else mkdir -p "$RESULTS_QNX"; log="$RESULTS_QNX/$name.log"; fi
# Runs as root: pidin only lists other users' processes for root.
probe="openplc-ctl status >/dev/null 2>&1 && echo service=started || echo service=stopped
  pid=\$(pidin -F '%a %N' | awk '\$2 == \"plc_main\" { print \$1; exit }')
  [ -n \"\$pid\" ] && echo plc_main=\$pid || echo plc_main=missing
  [ -e '$OPENPLC_RUNTIME_DIR/watchdog_fault' ] && echo fault_marker=present || echo fault_marker=absent"

[ "$name" = - ] || qnx_log_header > "$log"
bad=0
first=
samples=$(( duration / interval ))
for i in $(seq 1 "$samples"); do
  state=$(printf '%s\n' "$probe" | qnx_root 2>/dev/null | tr '\n' ' ' || true)
  echo "sample=$i $state" >> "$log"
  pid=$(printf '%s\n' "$state" | sed -n 's/.*plc_main=\([0-9][0-9]*\).*/\1/p')
  [ -n "$first" ] || first=$pid
  case "$state" in
    *service=started*plc_main=[0-9]*fault_marker=absent*) [ "$pid" = "$first" ] || bad=$((bad + 1)) ;;
    *) bad=$((bad + 1)) ;;
  esac
  [ "$i" -lt "$samples" ] && sleep "$interval"
done
echo "samples=$samples bad=$bad" >> "$log"
[ "$name" = - ] || echo "log: $log (samples=$samples bad=$bad)"
[ "$bad" -eq 0 ]
