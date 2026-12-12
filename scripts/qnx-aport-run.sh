#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the packaged runtime (aports/extra/openplc-runtime, ADR 0058) and put T3 through it. Needs
# the .apk that scripts/qnx-aports.sh built, still in the login user's local repository on the
# target. As root on the target: stop the lab runtime, install the package from that repository,
# `openplc-runtime setup`, start `openplc-runtime run` detached with its own data directory, then
# scripts/qnx-t3.sh against it (upload of the tank program, RUNNING, Modbus, stop). Afterwards,
# pass or fail: stop it, remove the package and everything it made, start the lab runtime again.
#
#   scripts/qnx-aport-run.sh
#
# Writes results/qnx/aport-run.log (install, setup, restore) and results/qnx/T3-apk.{log,md,json}.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
PREFIX=/usr/lib/openplc-runtime
DATA=/var/lib/openplc-runtime-apk
LOG_T=/var/log/openplc-runtime-apk.log
PID_T=/var/run/openplc-runtime-apk.pid
ADMIN_APK=$HOME/.local/state/openplc-qnx/runtime-admin-apk.json
pin=$REPO_ROOT/patches/v4.4.1.upstream

qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/aport-run.log
# shellcheck disable=SC2016  # $HOME of the login user on the target
home=$(qnx_ssh 'echo $HOME' | tr -d '\r')
case "$home" in /*) ;; *) die "no home directory for the login user on the target" ;; esac
# The package needs a newer python3-psutil than the lab image has; put the lab's version back after.
psutil_before=$(qnx_ssh "apk info -e python3-psutil >/dev/null && apk list -I python3-psutil 2>/dev/null | sed -n 's/^python3-psutil-\\([^ ]*\\) .*/\\1/p'" | tr -d '\r')
was_running=0
echo "openplc-ctl status" | qnx_root > /dev/null 2>&1 && was_running=1

restore() {
  echo "## restore: stop the packaged runtime, remove the package and what it made"
  # shellcheck disable=SC2016  # expands in the root shell on the target
  printf '%s\n' "pf='$PID_T'" \
    '[ -r "$pf" ] && kill -TERM "$(cat "$pf")" 2>/dev/null; i=0' \
    'while [ -r "$pf" ] && kill -0 "$(cat "$pf")" 2>/dev/null && [ "$i" -lt 30 ]; do sleep 1; i=$((i + 1)); done' \
    '[ -r "$pf" ] && kill -KILL "$(cat "$pf")" 2>/dev/null; rm -f "$pf"' \
    "apk del -q openplc-runtime && echo 'package removed'" \
    "rm -rf '$PREFIX' '$DATA' && echo 'left-overs removed (venvs, build output, data)'" \
    | qnx_root 2>&1
  if [ -n "$psutil_before" ]; then
    # apk add n=version pins it in the world file; the lab had it unpinned.
    echo "apk add -q 'python3-psutil=$psutil_before' && sed -i 's/^python3-psutil=.*/python3-psutil/' /etc/apk/world \
      && echo 'python3-psutil back to $psutil_before'" | qnx_root 2>&1
  fi
  if [ "$was_running" = 1 ]; then
    echo "openplc-ctl start" | qnx_root 2>&1 && echo "openplc-ctl status" | qnx_root 2>&1
  fi
}

rc=0
{
  UPSTREAM_FILE=$pin qnx_log_header
  echo "# The packaged runtime (aports/extra/openplc-runtime) on the lab image, then the lab install back."
  echo
  echo "## stop the lab runtime; install the package from the local repository; setup"
  # shellcheck disable=SC2016  # expands in the root shell on the target
  printf '%s\n' "openplc-ctl stop" \
    "apk add -q --repository '$home/packages/extra' openplc-runtime || exit 1" \
    'apk info -e openplc-runtime && apk info -d openplc-runtime | sed -n 2p' \
    "apk list -I python3-psutil 2>/dev/null | cut -d' ' -f1" \
    "openplc-runtime setup 2>&1 | grep -v '^\\[notice\\]' | tail -n 5" \
    "[ -f '$PREFIX/.installed' ] || exit 1" \
    "rm -f '$LOG_T'" \
    | qnx_root 2>&1 || rc=1
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
grep -q '^exit=0$' "$log" || rc=1

if [ "$rc" = 0 ]; then
  rm -f "$ADMIN_APK"   # a fresh data directory has no users; T3 makes the first admin
  start="on -d /bin/sh -c 'echo \$\$ > \"\$1\"; OPENPLC_PERSISTENT_DATA_DIR=\"\$2\" exec openplc-runtime run >> \"\$3\" 2>&1 < /dev/null' sh '$PID_T' '$DATA' '$LOG_T'
i=0; until curl -sk -o /dev/null https://127.0.0.1:$OPENPLC_HTTPS_PORT/ || [ \$i -ge 90 ]; do sleep 1; i=\$((i + 1)); done
curl -sk -o /dev/null https://127.0.0.1:$OPENPLC_HTTPS_PORT/ && echo 'packaged runtime answers on $OPENPLC_HTTPS_PORT'"
  T3_START=$start T3_RUNTIME_LOG=$LOG_T T3_SUFFIX=-apk UPSTREAM_FILE=$pin OPENPLC_QNX_ADMIN_FILE=$ADMIN_APK \
    bash "$REPO_ROOT/scripts/qnx-t3.sh" || rc=1
fi
restore 2>&1 | tr -d '\r' | tee -a "$log"
echo "exit=$rc" >> "$log"
echo "packaged runtime: exit=$rc (logs: aport-run.log, T3-apk.md)"
exit "$rc"
