#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Load test with a kernel trace on the QNX target (ADR 0050): the CPU hog of ADR 0045 above the web
# server, a Modbus TCP and REST flood from the ordinary login user (not root) at a priority above
# the hog, and tracelogger in limited mode over the loaded stretch. The tank must keep regulating,
# the watchdog must not trip, and the kernel trace must show the PLC's scan task on a CPU and its
# heartbeat pulses reaching the watchdog.
#
#   scripts/qnx-load-trace.sh
#
# Writes results/qnx/beban-trace.log (standard header, PASS/FAIL/INFO lines, a count) and
# results/qnx/beban-trace.md (the same checks as a table). States and COUNTS only: no times, no
# rates, no timestamps (QDL 4.6(i)). The trace file (.kev) stays under ~/.local/state/openplc-qnx/kev
# and is never committed. traceprinter is not on the QSTI; scripts/kev_count.py reads the file.
# Late scans (L3): the runtime's own scan counter (scan_stats.py), read over REST before and after
# the hog, printed as "late scans: N of M" (INFO, published even when N > 0).
# Settings by env: FLOOD_PRIO (default 13, above the hog's 12), FLOOD_WORKERS, FLOOD_S (covers
# the whole run), plus the HOG_*/SAMPLE_S/TRACE_* settings of demo/tank/tests/cpu-hog.sh.
# The lab admin comes from OPENPLC_QNX_ADMIN_FILE, as in scripts/qnx-t3.sh. See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"
FLOOD_PRIO=${FLOOD_PRIO:-13}; FLOOD_WORKERS=${FLOOD_WORKERS:-4}; FLOOD_S=${FLOOD_S:-200}
KEV_DIR=${OPENPLC_QNX_KEV_DIR:-$HOME/.local/state/openplc-qnx/kev}
T_KEV=/tmp/openplc-load-trace.kev
T_FLOOD=/tmp/openplc-flood.json
qnx_require_target
mkdir -p "$RESULTS_QNX" "$KEV_DIR"
log=$RESULTS_QNX/beban-trace.log
md=$RESULTS_QNX/beban-trace.md
work=$(mktemp -d)
flood_ssh=
trap 'rm -rf "$work"; [ -n "$flood_ssh" ] && kill "$flood_ssh" 2>/dev/null; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

rc=0
{
  qnx_log_header
  echo "# CPU hog above the web server + Modbus/REST flood from a non-root user + kernel trace (ADR 0050)."
  echo "# States and counts only, no times. Educational prototype, not for controlling real machinery."
  echo
  qnx_install_tank "$work" "$ADMIN_FILE" || { rc=$?; [ -s "$work/upload.log" ] || { echo "exit=1"; exit 1; }; }

  echo
  echo "## flood from the login user at priority $FLOOD_PRIO, $FLOOD_WORKERS worker(s)"
  printf 'rm -f %s %s\n' "$T_KEV" "$T_FLOOD" | qnx_root
  qnx_ssh "rm -f $T_FLOOD; on -p $FLOOD_PRIO python3 '$OPENPLC_PORT_DIR/demo/tank/tests/flood.py' --seconds $FLOOD_S \
    --workers $FLOOD_WORKERS --modbus-port 502 --https-port $OPENPLC_HTTPS_PORT --out $T_FLOOD" > "$work/flood.out" 2>&1 &
  flood_ssh=$!

  crashes() { echo "slog2info 2>/dev/null | grep -c 'terminated by uncaught signal' || true" | qnx_root 2>/dev/null | tr -dc '0-9'; }
  crash0=$(crashes)
  # L3: a REST bearer token for the hog script's late-scan readings (scan_stats.py). It goes to the
  # target on the root script's stdin, never on a command line or into a log.
  token=$(python3 - "$REPO_ROOT/scripts" "${QNX_HTTPS_URL:-}" "$ADMIN_FILE" <<'PY' 2>/dev/null || true
import json, sys
sys.path.insert(0, sys.argv[1])
from rtclient import Runtime
admin = json.load(open(sys.argv[3]))
rt = Runtime(sys.argv[2], timeout=20)
if rt.login(admin["user"], admin["password"]) == 200:
    print(rt.token)
PY
  )
  echo
  printf "STATS_TOKEN='%s' TANK_DIR='%s/demo/tank' TRACE_KEV='%s' sh '%s/demo/tank/tests/cpu-hog.sh'\n" \
    "$token" "$OPENPLC_PORT_DIR" "$T_KEV" "$OPENPLC_PORT_DIR" | qnx_root > "$work/hog.log" 2>&1 || rc=$?
  cat "$work/hog.log"
  # fail closed: both stretches must carry a count from the runtime's own scan counter
  if [ "$(grep -c '^INFO .*: late scans: [0-9][0-9]* of [0-9][0-9]* ' "$work/hog.log" || true)" = 2 ]; then
    echo "PASS late scans counted before and under the hog from the runtime's own scan counter"
  else
    login="REST login worked"; [ -n "$token" ] || login="no REST login"
    echo "FAIL no late-scan count for both stretches ($login)"; rc=1
  fi
  rpid=$(sed -n 's/^INFO REST server pid \([0-9][0-9]*\) .*/\1/p' "$work/hog.log" | head -n 1)
  hpids=$(sed -n 's/^INFO hog pids: //p' "$work/hog.log" | head -n 1)

  crash1=$(crashes)
  if [ -n "$crash0" ] && [ "$crash1" = "$crash0" ]; then
    echo "PASS slm logged no component terminated by a signal during the run"
  else
    echo "FAIL slm logged $(( ${crash1:-0} - ${crash0:-0} )) component(s) terminated by a signal during the run:"
    echo "slog2info | grep 'terminated by uncaught signal' | tail -n 3 | sed 's/^.*slm: //'" | qnx_root 2>/dev/null || true
    rc=1
  fi

  # ADR 0054: openplc-ctl makes poll the server's default selector; an epoll instance shows in pidin
  # as a connection of the process to itself. scripts/pidin_fds.py fails closed: no pidin block for
  # the pid (pidin failed, empty output, no pid) is a FAIL, never a count of 0.
  if [ -z "$rpid" ]; then
    echo "FAIL no REST server pid in the hog log, so its selector was not checked"; rc=1
  else
    echo "pidin -p $rpid fds" | qnx_root > "$work/fds.txt" 2>/dev/null || true
    if self=$(tr -d '\r' < "$work/fds.txt" | python3 "$(dirname "$0")/pidin_fds.py" "$rpid" 2>"$work/fds.err"); then
      if [ "$self" = 0 ]; then echo "PASS the REST server holds no epoll instance (poll selector, ADR 0054)"
      else echo "FAIL the REST server holds $self epoll connection(s) to itself"; rc=1; fi
    else
      echo "FAIL could not read the REST server's fds with pidin: $(head -n 1 "$work/fds.err")"; rc=1
    fi
  fi

  echo
  echo "## the flood"
  wait "$flood_ssh" || true
  flood_ssh=
  qnx_ssh "cat $T_FLOOD" > "$work/flood.json" 2>/dev/null || true
  fpid=$(python3 - "$work/flood.json" <<'PY' || true
import json, sys
try:
    f = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(1)
ok = f["uid"] != 0 and f["modbus_sent"] > 0 and f["rest_sent"] > 0
print("%s flood ran as uid %d (not root) at priority %d: Modbus %d sent, %d answered; REST %d sent, %d answered"
      % ("PASS" if ok else "FAIL", f["uid"], f["priority"], f["modbus_sent"], f["modbus_answered"],
         f["rest_sent"], f["rest_answered"]), file=sys.stderr)
print(f["pid"])
PY
  )
  [ -n "$fpid" ] || { echo "FAIL the flood wrote no counts"; tail -n 3 "$work/flood.out"; }

  echo
  echo "## kernel trace of the loaded stretch (scripts/kev_count.py)"
  kev=$KEV_DIR/beban-trace.kev
  if qnx_ssh "cat $T_KEV" > "$kev" 2>/dev/null && [ -s "$kev" ]; then
    python3 "$REPO_ROOT/scripts/kev_count.py" "$kev" ${rpid:+--rest-pid "$rpid"} ${fpid:+--flood-pid "$fpid"} ${hpids:+--hog-pids "$hpids"} || rc=1
  else
    echo "FAIL no kernel trace came back from the target"; rc=1
  fi
  printf 'rm -f %s %s\n' "$T_KEV" "$T_FLOOD" | qnx_root || true
  echo
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
# tar on the target warns about file times a moment ahead of its clock; those lines carry no result.
{ grep -v -E '^tar: .*time stamp .* in the future$' "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
{
  echo "# Load test with a kernel trace on QNX 8.0 (ADR 0050)"
  echo
  echo "Generated by \`scripts/qnx-load-trace.sh\` from \`results/qnx/beban-trace.log\`. States and counts only."
  echo
  grep -E '^# (uname|repo)' "$log" | sed 's/^# /- /'
  echo
  echo "| Result | Check |"
  echo "|---|---|"
  grep -E '^(PASS|FAIL|INFO) ' "$log" | sed -E 's/\|/\\|/g; s/^(PASS|FAIL|INFO) (.*)$/| \1 | \2 |/'
  echo
  echo "$pass of $((pass + fail)) checks passed."
} > "$md"
echo "log: $log ($pass of $((pass + fail)) passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ] && grep -q '^exit=0$' "$log"
