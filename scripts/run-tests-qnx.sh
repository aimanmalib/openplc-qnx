#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the upstream T1 (tests/host/run.sh) and T2 (pytest) suites on the QNX target, with the
# same selection as the Linux reference (tests/linux-reference/suites.conf), and copy the raw
# output back to results/qnx/<name>/ next to a header file. Reports are rendered from these
# files by scripts/testreport.py.
#
#   scripts/run-tests-qnx.sh [name]     default name: tests
#
# Needs the runtime installed on the target (scripts/build-qnx.sh) and a committed tree.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-tests}
case "$name" in *[!A-Za-z0-9._-]*|"") die "name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
out="$RESULTS_QNX/$name"
mkdir -p "$out"
qnx_push_repo
qnx_log_header > "$out/header.txt"
port="$OPENPLC_PORT_DIR/tests/linux-reference"
# shellcheck disable=SC2029  # the paths are meant to expand here, on the host
qnx_ssh "rm -rf /tmp/openplc-qnx-tests && mkdir -p /tmp/openplc-qnx-tests/out &&
  tar -c -f - -C '$OPENPLC_PREFIX' --exclude=./build --exclude=./venvs . |
  CONF='$port/suites.conf' WORK=/tmp/openplc-qnx-tests/work OUT=/tmp/openplc-qnx-tests/out \
  bash '$port/run-baselines.sh'; echo \"run-baselines exit=\$?\"" | tee "$out/console.log"
qnx_ssh "tar -c -f - -C /tmp/openplc-qnx-tests/out ." | tar -x -f - -C "$out" \
  || die "could not copy the test output back from $QNX_HOST"
echo "results: $out"
