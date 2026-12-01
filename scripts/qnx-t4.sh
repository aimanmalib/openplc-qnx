#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# T4 on the QNX target: the tank program runs for SOAK_S seconds (default 1800) and three
# watchers run side by side; writes results/qnx/T4.log with the standard header.
#
#   scripts/qnx-t4.sh [log-name]      default T4
#
# Steps: copy the committed tree to the target; restart the runtime; upload the tank program as
# the Editor built it (modbus_master on, qnx_resmgr off) and wait for RUNNING. Then, together:
#   service  scripts/soak.sh as root every PROBE_S s: service started, the same plc_main process
#            (no restart), no watchdog_fault marker
#   rest     scripts/runtime-check.py --watch every STATUS_S s: /api/status says RUNNING
#   tank     demo/tank/tests/soak.py as the login user: plant.py --io modbus, one verdict per window
# Last, the runtime log lines written during the run are searched for watchdog faults. States
# only; no timing or overrun figures are measured or published (PRD M1). Educational prototype,
# not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-T4}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
SOAK_S=${SOAK_S:-1800}
PROBE_S=${PROBE_S:-60}
STATUS_S=${STATUS_S:-60}
WINDOW_S=${WINDOW_S:-300}
for v in "$SOAK_S" "$PROBE_S" "$STATUS_S" "$WINDOW_S"; do
  case "$v" in ''|*[!0-9]*|0) die "SOAK_S, PROBE_S, STATUS_S and WINDOW_S are whole seconds above 0" ;; esac
done
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
RTLOG=$OPENPLC_LOG_FILE

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
work=$(mktemp -d)
trap 'rm -rf "$work"; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo "# T4: the tank program for $SOAK_S s; states only, no timing or overrun figures (PRD M1)."
  echo
  echo "## restart the runtime and upload the tank program (demo/tank/payload/program.zip)"
  qnx_push_repo
  printf '%s\n' "openplc-ctl restart >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  qnx_tunnel "$OPENPLC_HTTPS_PORT"
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$REPO_ROOT/demo/tank/payload/program.zip" --hold 5 --every 5 || rc=$?
  start_line=$(printf '%s\n' "wc -l < '$RTLOG'" | qnx_root | tr -dc '0-9')
  echo
  if [ "$rc" = 0 ]; then
    echo "## run: service, REST status and tank watchers side by side"
    bash "$REPO_ROOT/scripts/soak.sh" "$SOAK_S" "$PROBE_S" - > "$work/service" 2>&1 & p1=$!
    python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
      --watch --hold "$SOAK_S" --every "$STATUS_S" > "$work/rest" 2>&1 & p2=$!
    qnx_ssh "python3 '$OPENPLC_PORT_DIR/demo/tank/tests/soak.py' --seconds '$SOAK_S' --window '$WINDOW_S'" \
      > "$work/tank" 2>&1 & p3=$!
    r1=0; r2=0; r3=0
    wait "$p1" || r1=$?; wait "$p2" || r2=$?; wait "$p3" || r3=$?
    for part in service rest tank; do
      echo
      echo "### $part"
      cat "$work/$part"
    done
    echo
    echo "## runtime log lines written during the run that mention a watchdog fault"
    # shellcheck disable=SC2016  # expanded on the target
    faults=$(printf '%s\n' "tail -n +$((start_line + 1)) '$RTLOG' | grep -ai 'watchdog' | grep -aiv 'SCHED_FIFO priority' || true" \
      | qnx_root 2>&1 | tr -d '\r')
    if [ -z "$faults" ]; then echo "none"; else printf '%s\n' "$faults"; r1=1; fi
    echo
    echo "service=$r1 rest=$r2 tank=$r3"
    [ "$r1$r2$r3" = 000 ] || rc=1
  fi
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
