#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# The lab checker on the QNX target (ADR 0044); writes results/qnx/check-tank.log with the standard header.
#
#   scripts/qnx-lab-check.sh [log-name]      default check-tank
#
# Steps: copy the committed tree to the target and install it (the copy replaces the port directory and
# with it the built openplc-wd), reload the supervisor, upload the tank program with /dev/openplc on and
# the Modbus master dropped, then run demo/tank/tests/lab-check.sh as root: `openplc-ctl check tank` in
# English and Malay, and two controls the checker must refuse (a step that wants the wrong output; the plant
# simulator writing the level while the checker runs).
# Env: HOLD_S (RUNNING hold after upload, default 10), OPENPLC_QNX_ADMIN_FILE (see scripts/qnx-check.sh).
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-check-tank}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
HOLD_S=${HOLD_S:-10}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
qnx_tank_bundle "" "$work/bundle.zip" || die "could not make the tank bundle"

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## install the committed tree, reload the supervisor, upload the tank program with /dev/openplc on"
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; rc=1; }
  printf '%s\n' "openplc-ctl reload >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/bundle.zip" --hold "$HOLD_S" || rc=$?
  echo
  if [ "$rc" = 0 ]; then
    { printf "TANK_DIR='%s/demo/tank'; export TANK_DIR\n" "$OPENPLC_PORT_DIR"
      cat "$REPO_ROOT/demo/tank/tests/lab-check.sh"
    } | qnx_root || rc=$?
  fi
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
