#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Stress and resilience tests of /dev/openplc on the QNX target (slice P12b). Two logs with the
# standard header:
#   results/qnx/resmgr-tekanan.log   25 plugin start/stop pairs while a client holds files open
#                                    (tests/lifecycle --hold-open, as root), then two processes
#                                    doing 1,000 write/read cycles each with the PLC running
#                                    (plugins/qnx_resmgr/tests/rw2.sh)
#   results/qnx/tangki-devfs.log     the tank plant on the target through /dev/openplc and the
#                                    resilience scenarios (demo/tank/tests/devfs-scenarios.sh)
#
#   scripts/qnx-resmgr-stress.sh
#
# Before the tests it uploads the tank program with conf/qnx_resmgr.json added and
# conf/modbus_master.json dropped (as scripts/qnx-resmgr.sh does), so /dev/openplc is the only
# input source. Env: OPENPLC_QNX_ADMIN_FILE (see scripts/qnx-check.sh), HOLD_S (default 10).
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

HOLD_S=${HOLD_S:-10}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
PLUGIN_DIR=$OPENPLC_PORT_DIR/plugins/qnx_resmgr

qnx_require_target
mkdir -p "$RESULTS_QNX"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 "$REPO_ROOT/scripts/payload.py" variant "$REPO_ROOT/demo/tank/payload/program.zip" "$work/program.zip" \
  --add "conf/qnx_resmgr.json=$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr.json" --drop conf/modbus_master.json >/dev/null \
  || die "could not make the upload bundle"

# as_root SCRIPT-TEXT: run sh text as root on the target with the port settings exported
as_root() {
  { echo "DIR='$PLUGIN_DIR'; SRC='$OPENPLC_PREFIX'; CC='$OPENPLC_CC'; PORT='$OPENPLC_PORT_DIR'; export DIR SRC CC PORT"
    echo "$1"; } | qnx_root
}

rc=0
stress="$RESULTS_QNX/resmgr-tekanan.log"
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## build on the target; 25 start/stop pairs with a client holding files open (root)"
  qnx_push_repo
  as_root 'echo "> $(cc --version | head -n 1)"
make -C "$DIR" OPENPLC_SRC="$SRC" CC="$CC" TEST_LIBS=-lpthread clean libqnx_resmgr.so tests/lifecycle >/dev/null &&
cd "$DIR" && ./tests/lifecycle ./libqnx_resmgr.so --hold-open 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; exit $r' || rc=$?
  echo
  echo "## upload the tank program with conf/qnx_resmgr.json (REST API through an SSH tunnel)"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold "$HOLD_S" || rc=$?
  echo
  echo "## two processes, 1,000 write/read cycles each, PLC running (root)"
  as_root 'sh "$PORT/plugins/qnx_resmgr/tests/rw2.sh" /dev/openplc 1000 2>&1' || rc=$?
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$stress"
grep -q '^exit=0$' "$stress" || die "stress tests failed; see $stress"

tank="$RESULTS_QNX/tangki-devfs.log"
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  trc=0
  as_root 'sh "$PORT/demo/tank/tests/devfs-scenarios.sh" 2>&1' || trc=$?
  echo
  echo "## after (a): a program upload to the PLC core the restarted server reattached to"
  echo "# Open issue (ADR 0015): the core can stay TRANSITIONING here. Recorded, not counted."
  qnx_https_tunnel
  if python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold "$HOLD_S"; then echo "INFO upload after (a): RUNNING"
  else
    echo "INFO upload after (a): did not reach RUNNING (open issue, ADR 0015); PLC core threads:"
    as_root 'pidin -f an | while read -r p n; do case "$n" in *plc_main) pidin -p "$p" -F "%I %h %J %B" ;; esac; done
ls /dev/openplc 2>&1 | head -n 1' || true
  fi
  echo
  echo "## recovery: openplc-ctl restart, then the same upload must reach RUNNING"
  as_root 'openplc-ctl restart 2>&1' || trc=$?
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold "$HOLD_S" || trc=$?
  echo "exit=$trc"
} 2>&1 | tr -d '\r' | tee "$tank"
echo "logs: $stress $tank"
grep -q '^exit=0$' "$tank"
