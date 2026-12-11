#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Functional test of the qnx_resmgr plugin (/dev/openplc) on the QNX target; writes
# results/qnx/resmgr-fungsi.log with the standard header.
#
#   scripts/qnx-resmgr.sh [log-name]      default resmgr-fungsi
#
# Steps: copy the committed tree to the target; build the plugin there with the target's clang;
# run its lifecycle harness as root (25 load/start/stop/unload pairs, each one really attaching
# and detaching a test mount point); upload the tank program with conf/qnx_resmgr.json added and
# conf/modbus_master.json dropped (an upload enables exactly the plugins whose conf is in the
# bundle; with the plant's Modbus poller off, /dev/openplc is the only input source); then run
# plugins/qnx_resmgr/tests/devfs.sh as root, then plugins/qnx_resmgr/tests/notify.sh (io_notify:
# select() and ionotify() pulses, ADR 0043), and check that the login user, who is not root,
# cannot read the 0660 root files. Env: HOLD_S (RUNNING hold after upload, default 10),
# OPENPLC_QNX_ADMIN_FILE (see scripts/qnx-check.sh). Educational prototype, not for controlling
# real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-resmgr-fungsi}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
HOLD_S=${HOLD_S:-10}
case "$HOLD_S" in ''|*[!0-9]*) die "HOLD_S is whole seconds" ;; esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
PLUGIN_DIR=$OPENPLC_PORT_DIR/plugins/qnx_resmgr

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 "$REPO_ROOT/scripts/payload.py" variant "$REPO_ROOT/demo/tank/payload/program.zip" "$work/program.zip" \
  --add "conf/qnx_resmgr.json=$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr.json" --drop conf/modbus_master.json >/dev/null \
  || die "could not make the upload bundle"

build_part() {
  echo "DIR='$PLUGIN_DIR'; SRC='$OPENPLC_PREFIX'; CC='$OPENPLC_CC'; export DIR SRC CC"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
c 'cc --version | head -n 1'
c 'make -C "$DIR" OPENPLC_SRC="$SRC" CC="$CC" TEST_LIBS=-lpthread clean libqnx_resmgr.so tests/lifecycle tests/notify >/dev/null' &&
c 'cd "$DIR" && ./tests/lifecycle ./libqnx_resmgr.so'
R
}

after_upload_part() {
  echo "PREFIX='$OPENPLC_PREFIX'; export PREFIX"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; }
c 'grep "^qnx_resmgr\|^modbus_master" "$PREFIX/plugins.conf"'
c 'grep "QNX_RESMGR" /var/log/openplc-runtime.log | tail -n 3'
c 'ls -ld /dev/openplc'
c 'ls -l /dev/openplc/ix | head -n 3'
R
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## build on the target and lifecycle harness as root"
  qnx_push_repo
  build_part | qnx_root || rc=$?
  echo
  echo "## upload the tank program with conf/qnx_resmgr.json (REST API through an SSH tunnel)"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold "$HOLD_S" || rc=$?
  echo
  echo "## plugin state after the upload"
  after_upload_part | qnx_root || true
  echo
  echo "## plugins/qnx_resmgr/tests/devfs.sh as root"
  { echo 'set --'; cat "$REPO_ROOT/plugins/qnx_resmgr/tests/devfs.sh"; } | qnx_root || rc=$?
  echo
  echo "## plugins/qnx_resmgr/tests/notify.sh as root (io_notify)"
  { echo "set -- '$PLUGIN_DIR/tests/notify'"; cat "$REPO_ROOT/plugins/qnx_resmgr/tests/notify.sh"; } | qnx_root || rc=$?
  echo
  echo "## the login user is not root: files are mode 0660 owner root"
  if out=$(qnx_ssh 'id -un; cat /dev/openplc/status' 2>&1); then
    echo "$out"; echo "FAIL a user who is not root read /dev/openplc/status"; rc=1
  else
    echo "$out"; case "$out" in *"Permission denied"*) echo "PASS read refused" ;; *) echo "FAIL unexpected error"; rc=1 ;; esac
  fi
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
