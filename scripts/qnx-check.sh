#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Check the OpenPLC Runtime installed on the QNX target (scripts/build-qnx.sh) and keep the
# result as a results/qnx log with the standard header.
#
#   scripts/qnx-check.sh core [log-name]      default g1-teras: patches applied, plc_main built
#                                             on the target, server started, GET /api/ping
#   scripts/qnx-check.sh payload [log-name]   default g1-running: the tank payload is uploaded,
#                                             compiled on the target and RUNNING for HOLD_S s
#
# The REST checks run on this machine through an SSH tunnel to the target
# (scripts/runtime-check.py). Env: HOLD_S (default 60), PAYLOAD (default
# demo/tank/payload/program.zip), OPENPLC_QNX_ADMIN_FILE (lab admin credentials, mode 0600,
# default ~/.local/state/openplc-qnx/runtime-admin.json). See scripts/lib-qnx.sh for the rest.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

mode=${1:-}
case "$mode" in
  core) name=${2:-g1-teras} ;;
  payload) name=${2:-g1-running} ;;
  *) die "usage: $0 core|payload [log-name]" ;;
esac
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
HOLD_S=${HOLD_S:-60}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
PAYLOAD=${PAYLOAD:-$REPO_ROOT/demo/tank/payload/program.zip}
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
tag=$(upstream_get tag)

target_part() {
  echo "PREFIX='$OPENPLC_PREFIX'; TAG='$tag'; export PREFIX TAG"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; }
c 'git -C "$PREFIX" log --oneline "$TAG..HEAD"'
c 'ls -l "$PREFIX/build/plc_main"'
c 'cc --version | head -n 1'
c 'openplc-ctl start'
c 'openplc-ctl status'
R
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## on the target (root through sudo)"
  target_part | qnx_root || rc=$?
  echo
  echo "## REST API from this machine, through an SSH tunnel to the target"
  qnx_https_tunnel
  if [ "$mode" = core ]; then
    python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" --ping || rc=$?
  else
    python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
      --payload "$PAYLOAD" --hold "$HOLD_S" || rc=$?
  fi
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
