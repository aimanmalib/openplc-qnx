#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Compatibility matrix on the QNX target: every program in tests/compat/programs.json that
# `python3 scripts/compat.py build` turned into a program.zip (OpenPLC Editor, on this machine) is
# uploaded to the runtime installed by scripts/build-qnx.sh, compiled on the target, started, held,
# checked by the debug WebSocket MD5 and stopped (scripts/compat.py run). Writes
# results/qnx/compat.log (uname header + the run) and results/qnx/compat.md (the table). The tank
# program is uploaded again at the end so the lab is left as it was found.
#
#   python3 scripts/compat.py build     # first, on this machine (needs xvfb-run, node)
#   scripts/qnx-compat.sh
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
TANK=$REPO_ROOT/demo/tank/payload/program.zip

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/compat.log"

echo "openplc-ctl start" | qnx_root >&2 || die "the runtime did not start on $QNX_HOST"
rc=0
{
  qnx_log_header
  echo "# Compatibility matrix: third-party OpenPLC programs built with the Editor, run on the QNX target."
  echo "# Educational prototype, not for controlling real machinery."
  echo
  qnx_tunnel "$OPENPLC_HTTPS_PORT"
  python3 "$REPO_ROOT/scripts/compat.py" run --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --restore "$TANK" || rc=$?
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"

python3 "$REPO_ROOT/scripts/compat.py" report "$RESULTS_QNX/compat.md" \
  --uname "$(sed -n 's/^# uname -a: //p' "$log" | head -n 1)"
grep -q '^exit=0$' "$log"
