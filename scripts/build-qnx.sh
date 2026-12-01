#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build and install OpenPLC Runtime on the QNX target: copy the committed repository there,
# run port/qnx/install-qnx.sh natively as root (clang on the target; nothing is cross-compiled) and
# keep the full output as a results/qnx log with the standard header.
#
#   scripts/build-qnx.sh [log-name]     default log name: build
#
# Exit 1 with one line when the target is offline. See scripts/lib-qnx.sh for env settings.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-build}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
qnx_push_repo
{
  qnx_log_header
  echo
  # The installer needs root; QSTI closes SSH for root, so it runs through sudo (qnx_root).
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root 2>&1
} | tee "$log"
rc=${PIPESTATUS[0]}
echo "exit=$rc" >> "$log"
echo "log: $log"
exit "$rc"
