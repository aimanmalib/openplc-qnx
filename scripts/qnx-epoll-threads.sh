#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# epoll from several threads at once on the QNX target (ADR 0054): runs port/qnx/tests/epoll_threads.py
# with the runtime's Python, as the login user, REPEATS times per case, and records how each run
# ended: all threads finished, threads still blocked at the deadline (or timeout ended it), or the process killed by a
# signal. The epoll cases show the QNX defect (INFO lines); the poll cases and the default selector
# with port/qnx/python on PYTHONPATH (what openplc-ctl does) must finish every run (PASS/FAIL).
#
#   scripts/qnx-epoll-threads.sh
#
# Writes results/qnx/epoll-threads.log (standard header, PASS/FAIL/INFO lines, a count). States and
# counts only, no times (QDL 4.6(i)). Settings by env: REPEATS (default 3), THREADS (8), LOOPS (300).
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
REPEATS=${REPEATS:-3}; THREADS=${THREADS:-8}; LOOPS=${LOOPS:-300}
qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/epoll-threads.log
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
py=$OPENPLC_PREFIX/venvs/runtime/bin/python3
tool=$OPENPLC_PORT_DIR/port/qnx/tests/epoll_threads.py
shim=$OPENPLC_PORT_DIR/port/qnx/python

# run_case LABEL CASE ENV: REPEATS runs; prints "ok N, blocked N, SIGSEGV N, SIGABRT N, other N".
run_case() {
  # shellcheck disable=SC2016  # $r, $? and $1.. expand on the target
  qnx_ssh "r=0; while [ \$r -lt $REPEATS ]; do $3 timeout 120 '$py' '$tool' $2 --threads $THREADS --loops $LOOPS \
    >/dev/null 2>&1; echo \$?; r=\$((r + 1)); done" | tr -d '\r' | awk '
      $1 == 0 { ok++ } $1 == 1 || $1 == 124 { bl++ } $1 == 139 { sv++ } $1 == 134 { ab++ }
      $1 != 0 && $1 != 1 && $1 != 124 && $1 != 139 && $1 != 134 { ot++ }
      END { printf "ok %d, blocked %d, SIGSEGV %d, SIGABRT %d, other %d\n", ok, bl, sv, ab, ot }'
}

# pidin_control LABEL SELECTOR-CODE: start the runtime's Python holding one selector, read its fds
# with pidin and print what scripts/pidin_fds.py counts (or "unreadable"). The control for the
# REST server's check in scripts/qnx-load-trace.sh: an epoll instance must count, poll must not.
pidin_control() {
  # shellcheck disable=SC2016  # $! and $p expand on the target
  printf '%s -c "import select, time; s = %s; time.sleep(30)" >/dev/null 2>&1 &\np=$!\nsleep 3\necho "PID $p"\npidin -p $p fds\nkill $p\n' \
    "'$py'" "$2" | qnx_root > "$work/ctl.txt" 2>/dev/null || true
  local pid
  pid=$(tr -d '\r' < "$work/ctl.txt" | sed -n 's/^PID \([0-9][0-9]*\)$/\1/p')
  tr -d '\r' < "$work/ctl.txt" | grep -v '^PID ' | python3 "$REPO_ROOT/scripts/pidin_fds.py" "${pid:-0}" 2>/dev/null \
    || echo unreadable
}

{
  qnx_log_header
  echo "# epoll and poll from $THREADS threads at once, $LOOPS loops each, $REPEATS runs per case (ADR 0054)."
  echo "# The runtime's Python as the login user. States and counts only, no times."
  echo
  qnx_push_repo
  qnx_ssh "'$py' -c 'import sys; print(\"# python\", sys.version.split()[0], sys.platform)'" | tr -d '\r'
  echo
  echo "## the QNX defect: epoll"
  for c in epoll-open-close epoll-reuse; do
    echo "INFO $c: $(run_case "$c" "$c" '')"
  done
  echo "INFO default-open-close without port/qnx/python: $(run_case d default-open-close '')"
  echo
  echo "## the port: poll"
  for c in poll-open-close poll-reuse; do
    res=$(run_case "$c" "$c" '')
    case $res in "ok $REPEATS,"*) echo "PASS $c: $res" ;; *) echo "FAIL $c: $res" ;; esac
  done
  res=$(run_case d default-open-close "PYTHONPATH='$shim'")
  case $res in
    "ok $REPEATS,"*) echo "PASS default-open-close with port/qnx/python (as openplc-ctl starts the runtime): $res" ;;
    *) echo "FAIL default-open-close with port/qnx/python (as openplc-ctl starts the runtime): $res" ;;
  esac
  echo
  echo "## control for the load test's pidin check (scripts/pidin_fds.py)"
  n=$(pidin_control epoll 'select.epoll()')
  case $n in ''|unreadable|0) echo "FAIL a process holding one epoll shows $n connection(s) to itself in pidin" ;;
    *) echo "PASS a process holding one epoll shows $n connection(s) to itself in pidin" ;; esac
  n=$(pidin_control poll 'select.poll()')
  [ "$n" = 0 ] && echo "PASS a process holding a poll object shows 0 connections to itself in pidin" \
    || echo "FAIL a process holding a poll object shows $n connection(s) to itself in pidin"
  res=$(qnx_ssh "PYTHONPATH='$shim' '$py' -c 'import selectors; print(selectors.DefaultSelector.__name__)'" | tr -d '\r')
  [ "$res" = PollSelector ] && echo "PASS with port/qnx/python the default selector is PollSelector" \
    || echo "FAIL with port/qnx/python the default selector is $res, not PollSelector"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{ cat "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
echo "log: $log ($pass of $((pass + fail)) passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ]
