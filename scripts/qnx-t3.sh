#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# T3 on the QNX target: the end-to-end test (tests/e2e/t3.py) against the runtime installed by
# scripts/build-qnx.sh, with the tank plant stub (demo/tank/modbus.py) running on the target where
# the program's Modbus master expects it. Writes results/qnx/T3.md (report), results/qnx/T3.json (raw
# steps), results/qnx/T3.log (header + the test's own output) and results/status-port.md
# (scripts/status-port.py). The test itself runs on this machine through an SSH tunnel.
#
#   scripts/qnx-t3.sh
#   AFTER_KILL=1 scripts/qnx-t3.sh   restart the runtime, kill -9 the REST server, wait until the
#                                    supervisor restarts it on the same PLC core, then run T3
#                                    against that core (ADR 0032). Writes results/qnx/T3-after-kill.*
#                                    and leaves results/status-port.md alone.
#   T3_START='<root sh>' T3_RUNTIME_LOG=<path>   start the runtime with that command instead of
#                                    openplc-ctl start, and read its log from that path
#                                    (scripts/qnx-aport-run.sh, the packaged runtime)
#   UPSTREAM_FILE=patches/v4.4.0.upstream T3_SUFFIX=-v4.4.0 scripts/qnx-t3.sh
#                                    the same test against a runtime built from another upstream
#                                    pin (scripts/qnx-upstream-next.sh, ADR 0034); writes
#                                    results/qnx/T3-v4.4.0.* and leaves results/status-port.md alone.
#
# The lab admin comes from OPENPLC_QNX_ADMIN_FILE (default ~/.local/state/openplc-qnx/runtime-admin.json,
# created by scripts/qnx-check.sh), so the runtime keeps its users. See scripts/lib-qnx.sh for the rest.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
PAYLOAD=${PAYLOAD:-$REPO_ROOT/demo/tank/payload/program.zip}
AFTER_KILL=${AFTER_KILL:-0}
case "$AFTER_KILL" in 0) suffix= ;; 1) suffix=-after-kill ;; *) die "AFTER_KILL is 0 or 1" ;; esac
title=${suffix:+, after kill -9 of the REST server}
if [ -n "${T3_SUFFIX:-}" ]; then
  case "$T3_SUFFIX" in -*[!A-Za-z0-9._-]*|-) die "T3_SUFFIX is '-' then letters, digits, '.', '_' or '-'" ;; -*) ;;
    *) die "T3_SUFFIX starts with '-'" ;; esac
  suffix=$suffix$T3_SUFFIX
  title="$title, upstream $(upstream_get tag)"
fi
PLANT_PORT=5020
STUB=/tmp/openplc-plant-stub

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/T3$suffix.log"
report="$RESULTS_QNX/T3$suffix.md"
work=$(mktemp -d)

stop_stub() {
  # shellcheck disable=SC2029  # the paths expand here
  qnx_ssh "[ -r '$STUB.pid' ] && kill \"\$(cat '$STUB.pid')\" 2>/dev/null; rm -f '$STUB.pid' '$STUB.py'" || true
}
trap 'stop_stub; rm -rf "$work"' EXIT

if [ "$AFTER_KILL" = 1 ]; then
  echo "openplc-ctl restart" | qnx_root >&2 || die "the runtime did not restart on $QNX_HOST"
else
  echo "${T3_START:-openplc-ctl start}" | qnx_root >&2 || die "the runtime did not start on $QNX_HOST"
fi
# The plant stub runs as the login user; `on -d` detaches it from this SSH session.
qnx_ssh "cat > '$STUB.py'" < "$REPO_ROOT/demo/tank/modbus.py"
# shellcheck disable=SC2016,SC2029  # $$ expands on the target; the paths here
qnx_ssh "on -d /bin/sh -c 'echo \$\$ > \"\$1.pid\"; exec python3 \"\$1.py\" serve --port $PLANT_PORT > \"\$1.log\" 2>&1 < /dev/null' sh '$STUB'"

rc=0
{
  qnx_log_header
  echo "# T3 end-to-end on the QNX target. Educational prototype, not for controlling real machinery."
  echo
  if [ "$AFTER_KILL" = 1 ]; then
    echo "## kill -9 of the REST server first; T3 then runs on the PLC core the restarted server reattached to"
    # shellcheck disable=SC2016  # expands in the root shell on the target
    echo 'pf='"'$OPENPLC_STATE_DIR/webserver.pid'"'
core() { pidin -f an | while read -r p n; do case "$n" in *plc_main) printf "%s " "$p" ;; esac; done; }
i=0; while [ "$i" -lt 30 ] && [ -z "$(core)" ]; do sleep 1; i=$((i + 1)); done
old=$(cat "$pf"); core1=$(core); kill -9 "$old"
i=0; new=
while [ "$i" -lt 60 ]; do
  new=$(cat "$pf" 2>/dev/null)
  [ -n "$new" ] && [ "$new" != "$old" ] && openplc-ctl status > /dev/null 2>&1 && break
  sleep 1; i=$((i + 1))
done
core2=$(core)
echo "REST server pid $old killed (-9), supervisor restarted it as pid $new; PLC core plc_main $core1-> $core2"
[ -n "$core1" ] && [ "$core1" = "$core2" ] && [ -n "$new" ] && [ "$new" != "$old" ]' | qnx_root || rc=1
    echo
  fi
  qnx_tunnel "$OPENPLC_HTTPS_PORT" "$OPENPLC_MODBUS_PORT" "$PLANT_PORT"
  modbus_local=QNX_LOCAL_$OPENPLC_MODBUS_PORT
  plant_local=QNX_LOCAL_$PLANT_PORT
  python3 "$REPO_ROOT/tests/e2e/t3.py" --url "$QNX_HTTPS_URL" --modbus "127.0.0.1:${!modbus_local}" \
    --plant "127.0.0.1:${!plant_local}" --payload "$PAYLOAD" --admin-file "$ADMIN_FILE" \
    --out "$work/t3.json" || rc=$?
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"

echo "tail -n 80 '${T3_RUNTIME_LOG:-$OPENPLC_LOG_FILE}'" | qnx_root > "$work/runtime.log" 2>&1 || true
[ -s "$work/t3.json" ] || die "t3.py wrote no results (see $log)"
cp "$work/t3.json" "$RESULTS_QNX/T3$suffix.json"
python3 "$REPO_ROOT/scripts/t3report.py" --results "$work/t3.json" \
  --title "T3 end-to-end on the QNX target (QSTI in QEMU)$title" \
  --uname "$(qnx_ssh 'uname -a' | tr -d '\r')" \
  --upstream "$(upstream_get tag) $(upstream_get commit)" --repo "$(git -C "$REPO_ROOT" rev-parse HEAD)" \
  --runtime-log "$work/runtime.log" > "$report"
[ -n "$suffix" ] || python3 "$REPO_ROOT/scripts/status-port.py" --t3 "$RESULTS_QNX/T3.json"
echo "wrote $report, $RESULTS_QNX/T3$suffix.json and $log"
grep -q '^exit=0$' "$log"
