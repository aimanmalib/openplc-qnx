#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Check patch 0011 on the QNX target (ADR 0062): the EtherDOG leftover search reads
# /proc/<pid>/exefile, so it finds a running copy of a binary that the /proc/<pid>/exe search
# missed. Runs scripts/qnx-exefile-check.py with the installed runtime and its venv, in a
# temporary directory on the target, and keeps the output with the standard header:
#   results/qnx/exefile-check.log
#
#   scripts/qnx-exefile-check.sh
#
# Needs the runtime installed on the target (scripts/build-qnx.sh). See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

qnx_require_target
mkdir -p "$RESULTS_QNX"
remote=$(qnx_ssh 'mktemp -d /tmp/exefile-check.XXXXXX' | tr -d '\r')
[ "${remote#/tmp/exefile-check.}" != "$remote" ] || die "could not make a directory on the target"
trap 'qnx_ssh "rm -rf $remote" || true' EXIT

log="$RESULTS_QNX/exefile-check.log"
set +e
{
  qnx_log_header
  echo
  # The logger's clock prefix is dropped: results keep counts, not times.
  # shellcheck disable=SC2029  # the paths are meant to expand here, on the host
  qnx_ssh "cd '$OPENPLC_PREFIX' && PYTHONPATH='$OPENPLC_PREFIX' '$OPENPLC_VENV/bin/python3' - '$remote' 2>&1" \
    < "$REPO_ROOT/scripts/qnx-exefile-check.py" | tr -d '\r' \
    | sed -e "s#$remote#<dir>#g" -e 's/^\[[0-9: -]*\] //'
  rc=${PIPESTATUS[0]}
  echo "exit=$rc"
} > "$log"
set -e
cat "$log"
grep -q '^exit=0$' "$log"
