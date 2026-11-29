#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Install OpenPLC Runtime v4 natively on QNX 8.0 (QSTI): apk packages, pinned upstream tag,
# this repository's patches, native build with clang, Python venv, QNX plugins.conf and the
# OpenRC service. Educational prototype, not for controlling real machinery.
#
#   sh port/qnx/install-qnx.sh                 install or update (run as root on the target)
#   sh port/qnx/install-qnx.sh --dry-run       print every step, change nothing
#   sh port/qnx/install-qnx.sh --plugins-conf <plugins_default.conf>
#                                              print the QNX plugins.conf to stdout
#
# Idempotent: each step checks whether its result is already there and skips it. No
# questions. A failure stops with one sentence naming the cause.
#
# Settings: openplc-qnx.conf next to this script (or OPENPLC_QNX_CONF). The pinned tag and
# commit come from UPSTREAM at the repository root.
#
# Status: skeleton. The step order is final; the build and venv steps are proven on the
# target one by one and recorded in docs/BUILD-LOG.md and results/qnx/.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
CONF=${OPENPLC_QNX_CONF:-$HERE/openplc-qnx.conf}
DRY=0

fail() { echo "install-qnx: $*" >&2; exit 1; }
say() { echo "==> $*"; }
run() {
  if [ "$DRY" = 1 ]; then echo "    [dry-run] $*"; else "$@"; fi
}

load_conf() {
  [ -r "$CONF" ] || fail "settings file not found: $CONF"
  # shellcheck source=/dev/null
  . "$CONF"
  [ -r "$ROOT/UPSTREAM" ] || fail "UPSTREAM pin file not found in $ROOT"
  UP_URL=$(sed -n 's/^url=//p' "$ROOT/UPSTREAM" | head -n 1)
  UP_TAG=$(sed -n 's/^tag=//p' "$ROOT/UPSTREAM" | head -n 1)
  UP_COMMIT=$(sed -n 's/^commit=//p' "$ROOT/UPSTREAM" | head -n 1)
  [ -n "$UP_URL" ] && [ -n "$UP_TAG" ] && [ -n "$UP_COMMIT" ] || fail "UPSTREAM lacks url, tag or commit"
  QNX_RESMGR_SO="$OPENPLC_PORT_DIR/plugins/qnx_resmgr/libqnx_resmgr.so"
  QNX_RESMGR_JSON="$OPENPLC_PORT_DIR/plugins/qnx_resmgr/qnx_resmgr.json"
  export QNX_RESMGR_SO QNX_RESMGR_JSON
}

# plugins_conf FILE: rewrite upstream plugins_default.conf for QNX. Plugins listed in
# OPENPLC_PLUGINS_ENABLED get enabled=1, the rest enabled=0, and the native qnx_resmgr
# plugin is appended (format: name,path,enabled,type,config_path[,venv_path]).
plugins_conf() {
  [ -r "$1" ] || fail "plugin defaults not found: $1"
  awk -F, -v OFS=, -v on=" ${OPENPLC_PLUGINS_ENABLED:-} " '
    /^[[:space:]]*(#|$)/ { print; next }
    { $3 = (index(on, " " $1 " ") ? 1 : 0); print }
    END {
      if (index(on, " qnx_resmgr ")) en = 1; else en = 0
      print "# QNX port: plugins not in OPENPLC_PLUGINS_ENABLED (openplc-qnx.conf) are disabled."
      print "qnx_resmgr," ENVIRON["QNX_RESMGR_SO"] "," en ",1," ENVIRON["QNX_RESMGR_JSON"] ","
    }' "$1"
}

need_target() {
  [ "$(uname -s)" = QNX ] || fail "this installer runs on QNX only (uname -s is $(uname -s))"
  [ "$(id -u)" = 0 ] || fail "run as root: the PLC core needs SCHED_FIFO and mlockall"
}

step_packages() {
  say "apk packages: $OPENPLC_APK_PACKAGES"
  missing=""
  for p in $OPENPLC_APK_PACKAGES; do
    apk info -e "$p" >/dev/null 2>&1 || missing="$missing $p"
  done
  if [ -z "$missing" ]; then echo "    already installed"; return 0; fi
  # shellcheck disable=SC2086
  run apk add $missing || fail "apk could not install:$missing"
}

step_upstream() {
  say "upstream $UP_TAG into $OPENPLC_PREFIX"
  if [ -d "$OPENPLC_PREFIX/.git" ]; then
    echo "    already cloned"
  else
    run git clone --quiet --branch "$UP_TAG" --depth 1 "$UP_URL" "$OPENPLC_PREFIX" \
      || fail "could not clone $UP_URL at $UP_TAG"
  fi
  [ "$DRY" = 1 ] && return 0
  base=$(git -C "$OPENPLC_PREFIX" rev-parse "$UP_TAG^{commit}" 2>/dev/null) \
    || fail "tag $UP_TAG missing in $OPENPLC_PREFIX"
  [ "$base" = "$UP_COMMIT" ] || fail "tag $UP_TAG is $base, UPSTREAM pins $UP_COMMIT"
}

step_patches() {
  say "patches from $OPENPLC_PORT_DIR/patches"
  set -- "$OPENPLC_PORT_DIR"/patches/*.patch
  if [ ! -e "$1" ]; then echo "    none"; return 0; fi
  if [ "$DRY" = 0 ] && [ "$(git -C "$OPENPLC_PREFIX" rev-list --count "$UP_TAG..HEAD")" = "$#" ]; then
    echo "    already applied"; return 0
  fi
  run git -C "$OPENPLC_PREFIX" -c user.name=openplc-qnx -c user.email=openplc-qnx@localhost \
    am --quiet --committer-date-is-author-date "$@" || fail "a patch did not apply cleanly on $UP_TAG"
}

step_build() {
  say "native build (CC=$OPENPLC_CC CXX=$OPENPLC_CXX)"
  run env CC="$OPENPLC_CC" CXX="$OPENPLC_CXX" cmake -S "$OPENPLC_PREFIX" -B "$OPENPLC_PREFIX/build" \
    || fail "cmake configure failed; see the output above"
  run cmake --build "$OPENPLC_PREFIX/build" || fail "the core build failed; see the output above"
  run make -C "$OPENPLC_PORT_DIR/plugins/qnx_resmgr" OPENPLC_SRC="$OPENPLC_PREFIX" CC="$OPENPLC_CC" \
    || fail "the qnx_resmgr plugin build failed"
}

step_venv() {
  say "Python venv $OPENPLC_VENV"
  if [ ! -x "$OPENPLC_VENV/bin/python3" ]; then
    run python3 -m venv --system-site-packages "$OPENPLC_VENV" || fail "could not create the venv"
  fi
  run "$OPENPLC_VENV/bin/python3" -m pip install --quiet -r "$OPENPLC_PREFIX/requirements.txt" \
    || fail "pip could not install the REST server requirements"
  # Python plugins get their own venv, made by upstream's script (as start_openplc.sh does).
  for p in $OPENPLC_PLUGINS_ENABLED; do
    [ -f "$OPENPLC_PREFIX/core/src/drivers/plugins/python/$p/requirements.txt" ] || continue
    [ -d "$OPENPLC_PREFIX/venvs/$p" ] && continue
    run sh -c 'cd "$1" && bash scripts/manage_plugin_venvs.sh install "$2"' sh "$OPENPLC_PREFIX" "$p" \
      || fail "could not create the venv for plugin $p"
  done
}

step_config() {
  say "runtime directories, plugins.conf and service"
  run mkdir -p "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR"
  if [ "$DRY" = 0 ]; then
    plugins_conf "$OPENPLC_PREFIX/plugins_default.conf" > "$OPENPLC_PREFIX/plugins.conf"
  else
    echo "    [dry-run] write $OPENPLC_PREFIX/plugins.conf"
  fi
  run cp "$CONF" /etc/openplc-qnx.conf
  run cp "$HERE/openplc-runtime.initd" "/etc/init.d/$OPENPLC_SERVICE"
  run chmod 0755 "/etc/init.d/$OPENPLC_SERVICE"
  run rc-update add "$OPENPLC_SERVICE" default || fail "rc-update could not add $OPENPLC_SERVICE"
  run touch "$OPENPLC_PREFIX/.installed"
}

main() {
  case "${1:-}" in
    --plugins-conf)
      [ $# -eq 2 ] || fail "usage: $0 --plugins-conf <plugins_default.conf>"
      load_conf
      plugins_conf "$2"; return 0 ;;
    --dry-run) DRY=1 ;;
    "") ;;
    *) fail "unknown option $1 (use --dry-run or --plugins-conf FILE)" ;;
  esac
  load_conf
  [ "$DRY" = 1 ] || need_target
  step_packages
  step_upstream
  step_patches
  step_build
  step_venv
  step_config
  say "done. Next: rc-service $OPENPLC_SERVICE start, then open https://<guest>:$OPENPLC_HTTPS_PORT"
}

main "$@"
