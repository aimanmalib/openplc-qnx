#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Install on a fresh QSTI image and prove the runtime starts at boot. Run it after the lab image
# was reset (the lab steps are in the operator notes): it copies the committed repository to the
# target, runs port/qnx/install-qnx.sh, starts the runtime, kills the server once to see the slm
# supervisor restart it, reboots the guest and waits for the runtime to answer without any
# command from us. Everything goes to one results/qnx log with the standard header.
#
#   scripts/qnx-clean-install.sh [log-name]      default log name: install-bersih
#
# Settings (env): OPENPLC_QNX_REBOOT_CMD, the host command that restarts the guest (default:
# the lab's "semula" through the same SSH config); OPENPLC_QNX_BOOT_WAIT, seconds to wait for the
# guest and then the runtime after the reboot (default 300). See scripts/lib-qnx.sh for the rest.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-install-bersih}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
REBOOT_CMD=${OPENPLC_QNX_REBOOT_CMD:-ssh -F $QNX_CFG -o BatchMode=yes wsl-makmal semula}
BOOT_WAIT=${OPENPLC_QNX_BOOT_WAIT:-300}

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"

step() { printf '\n## %s\n' "$*"; }
ctl() { echo "openplc-ctl $1" | qnx_root 2>&1; }

wait_for() {  # wait_for SECONDS COMMAND...: retry every 5 s
  local end=$((SECONDS + $1)); shift
  until "$@" >/dev/null 2>&1; do
    [ "$SECONDS" -lt "$end" ] || return 1
    sleep 5
  done
}

run_all() {
  qnx_log_header
  step "installer on the image as it is now"
  qnx_ssh 'ls /opt/openplc-runtime >/dev/null 2>&1 && echo "runtime already present" || echo "no /opt/openplc-runtime: fresh image"'
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root 2>&1 \
    || die "the installer failed"
  echo "installer exit=0"
  step "boot hook and supervisor configuration"
  qnx_ssh "grep -n 'openplc-qnx autostart' -A1 '$OPENPLC_BOOT_HOOK'; cat '$OPENPLC_SLM_CFG'"
  step "start, then kill the server once: slm restarts it"
  ctl start
  # shellcheck disable=SC2016  # $(cat ...) expands on the target
  echo 'kill -9 "$(cat '"$OPENPLC_STATE_DIR"'/webserver.pid)"' | qnx_root
  echo "sent SIGKILL to the server"
  wait_for 120 ctl status || die "the supervisor did not restart the server within 120 s"
  ctl status
  echo "slmctl -n $OPENPLC_SLM_DEV 'listall -v'" | qnx_root
  step "stop is not undone by the supervisor"
  ctl stop
  sleep 10
  ctl status || true
  step "reboot the guest; no start command after this point"
  ctl start
  $REBOOT_CMD 2>&1 | tail -n 3
  sleep 20  # let the old guest go down before asking whether it answers
  wait_for "$BOOT_WAIT" bash "$REPO_ROOT/scripts/sasaran.sh" hidup || die "the guest did not come back within $BOOT_WAIT s"
  wait_for "$BOOT_WAIT" ctl status || die "the runtime did not answer within $BOOT_WAIT s after boot"
  ctl status
  echo "slmctl -n $OPENPLC_SLM_DEV 'listall -v'" | qnx_root
  qnx_ssh "curl -sk https://127.0.0.1:$OPENPLC_HTTPS_PORT/api/ping; echo"
}

set +e
run_all 2>&1 | tee "$log"
rc=${PIPESTATUS[0]}
echo "exit=$rc" >> "$log"
echo "log: $log"
exit "$rc"
