#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Repeat the load test of ADR 0050 (scripts/qnx-load-trace.sh) RUNS times and keep one line per run,
# so a claim of "N of N runs" rests on a committed log, not on files left in the lab (ADR 0054).
#
#   scripts/qnx-load-repeat.sh
#
# Writes results/qnx/beban-trace-ulang.log (standard header, one PASS/FAIL line per run with its exit
# status, its own "N of M passed" count and its epoll check line, a count). Each run writes its full
# log to a scratch folder, so results/qnx/beban-trace.log stays the one run the docs quote.
# States and counts only, no times (QDL 4.6(i)).
# Settings by env: RUNS (default 6); the settings of scripts/qnx-load-trace.sh pass through.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
RUNS=${RUNS:-6}
qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/beban-trace-ulang.log
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

{
  qnx_log_header
  echo "# scripts/qnx-load-trace.sh run $RUNS times in a row on the same VM (ADR 0050, ADR 0054)."
  echo "# One line per run: exit status, the run's own pass count, its epoll check. Counts only, no times."
  echo
  k=1
  while [ "$k" -le "$RUNS" ]; do
    rc=0
    mkdir "$work/r$k"  # empty per run: a run that writes no log shows no count
    RESULTS_QNX=$work/r$k bash "$REPO_ROOT/scripts/qnx-load-trace.sh" > "$work/run$k.out" 2>&1 || rc=$?
    count=$(sed -n 's/^result: \(.*\)$/\1/p' "$work/r$k/beban-trace.log" 2>/dev/null | tail -n 1)
    ep=$(grep -E '^(PASS|FAIL) (the REST server|could not read|no REST server pid)' "$work/run$k.out" | tail -n 1)
    if [ "$rc" = 0 ] && [ "${ep%% *}" = PASS ]; then st=PASS; else st=FAIL; fi
    echo "$st run $k: exit $rc; ${count:-no result line}; ${ep:-no epoll check line}"
    [ "$st" = PASS ] || grep '^FAIL' "$work/run$k.out" | head -n 5 | sed 's/^/  /'
    k=$((k + 1))
  done
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{ cat "$work/run.log"; echo "result: $pass of $((pass + fail)) runs passed"; } > "$log"
echo "log: $log ($pass of $((pass + fail)) runs passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ]
