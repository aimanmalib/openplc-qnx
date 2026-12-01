#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# The tank demo through Modbus TCP on the QNX target (stretch R2, the modbus_master plugin);
# writes results/qnx/tank-modbus.log with the standard header.
#
#   scripts/qnx-tank-modbus.sh [log-name]      default tank-modbus
#
# Steps: copy the committed tree to the target; restart the runtime (so plc_main is the binary
# scripts/build-qnx.sh last built); upload the tank program as the Editor built it (its bundle
# enables modbus_master and leaves qnx_resmgr off, so Modbus is the PLC's only input path);
# show the plugin state; run demo/tank/tests/modbus-scenarios.py on the target as the login
# user. Env: HOLD_S (RUNNING hold after upload, default 10), OPENPLC_QNX_ADMIN_FILE (see
# scripts/qnx-check.sh). Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-tank-modbus}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
HOLD_S=${HOLD_S:-10}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"

restart_part() {
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
c 'openplc-ctl restart >/dev/null' && sleep 5 && c 'openplc-ctl status'
R
}

plugins_part() {
  echo "PREFIX='$OPENPLC_PREFIX'; export PREFIX"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; }
c 'grep -E "^(qnx_resmgr|modbus_master|modbus_slave)" "$PREFIX/plugins.conf"'
c 'grep "MODBUS_MASTER" /var/log/openplc-runtime.log | tail -n 3'
R
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## restart the runtime"
  qnx_push_repo
  restart_part | qnx_root || rc=$?
  echo
  echo "## upload the tank program (demo/tank/payload/program.zip, REST API through an SSH tunnel)"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$REPO_ROOT/demo/tank/payload/program.zip" --hold "$HOLD_S" || rc=$?
  echo
  echo "## plugin state after the upload"
  plugins_part | qnx_root || true
  echo
  qnx_ssh "python3 '$OPENPLC_PORT_DIR/demo/tank/tests/modbus-scenarios.py'" || rc=$?
  echo
  echo "## runtime log lines from the Modbus master during the run"
  plugins_part | qnx_root || true
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
