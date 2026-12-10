#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# The tank advisor on the QNX target (ADR 0031); writes results/qnx/advisor.log with the standard header.
#
#   scripts/qnx-advisor.sh [log-name]      default advisor
#
# Steps: copy the committed tree to the target and build the qnx_resmgr plugin there (the copy
# replaces the directory that holds the built library); upload the tank program with conf/qnx_resmgr.json
# at mode OPENPLC_ADVISOR_DEVFS_MODE (any user may read, only root writes) and conf/modbus_master.json
# dropped; run demo/advisor/tests/advisor-scenarios.sh as root (it starts the plant and runs the
# advisor as OPENPLC_ADVISOR_ID); then upload the usual 0660 bundle again.
# Model mode runs when LLM_URL, LLM_MODEL and LLM_KEY are set in this script's env. They reach the
# target on the SSH stdin of the root shell, never on a command line, a disk file or the log.
# Env: HOLD_S (RUNNING hold after upload, default 10), OPENPLC_QNX_ADMIN_FILE (see scripts/qnx-check.sh).
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-advisor}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
HOLD_S=${HOLD_S:-10}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
case "$OPENPLC_ADVISOR_ID" in *[!0-9:]*|"") die "OPENPLC_ADVISOR_ID is uid:gid" ;; esac
case "$OPENPLC_ADVISOR_DEVFS_MODE" in *[!0-7]*|"") die "OPENPLC_ADVISOR_DEVFS_MODE is an octal mode" ;; esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
CONF=$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr.json

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 - "$CONF" "$OPENPLC_ADVISOR_DEVFS_MODE" "$work/qnx_resmgr.json" <<'PY' || die "could not write the advisor conf"
import json, sys
conf = json.load(open(sys.argv[1]))
conf["mode"] = sys.argv[2]
json.dump(conf, open(sys.argv[3], "w"), indent=2)
PY
bundle() {  # bundle CONF OUT
  python3 "$REPO_ROOT/scripts/payload.py" variant "$REPO_ROOT/demo/tank/payload/program.zip" "$2" \
    --add "conf/qnx_resmgr.json=$1" --drop conf/modbus_master.json >/dev/null || die "could not make the upload bundle"
}
bundle "$work/qnx_resmgr.json" "$work/advisor.zip"
bundle "$CONF" "$work/usual.zip"

# scenario_part: the root shell's script. Model settings are exported only when all three are set.
scenario_part() {
  printf "ADV_DIR='%s/demo/advisor'; TANK_DIR='%s/demo/tank'; ADV_ID='%s'; export ADV_DIR TANK_DIR ADV_ID\n" \
    "$OPENPLC_PORT_DIR" "$OPENPLC_PORT_DIR" "$OPENPLC_ADVISOR_ID"
  if [ -n "${LLM_URL:-}" ] && [ -n "${LLM_MODEL:-}" ] && [ -n "${LLM_KEY:-}" ]; then
    printf "LLM_URL='%s'; LLM_MODEL='%s'; LLM_KEY='%s'; export LLM_URL LLM_MODEL LLM_KEY\n" \
      "$LLM_URL" "$LLM_MODEL" "$LLM_KEY"
  fi
  cat "$REPO_ROOT/demo/advisor/tests/advisor-scenarios.sh"
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## upload the tank program with /dev/openplc at mode $OPENPLC_ADVISOR_DEVFS_MODE (REST API through an SSH tunnel)"
  qnx_push_repo
  { echo "DIR='$OPENPLC_PORT_DIR/plugins/qnx_resmgr'; SRC='$OPENPLC_PREFIX'; CC='$OPENPLC_CC'"
    echo 'make -C "$DIR" OPENPLC_SRC="$SRC" CC="$CC" clean libqnx_resmgr.so >/dev/null && echo "built $DIR/libqnx_resmgr.so"'
  } | qnx_root || rc=$?
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/advisor.zip" --hold "$HOLD_S" || rc=$?
  echo
  [ "$rc" = 0 ] && { scenario_part | qnx_root || rc=$?; }
  echo
  echo "## upload the usual bundle again (/dev/openplc mode 0660)"
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/usual.zip" --hold "$HOLD_S" || rc=$?
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
