#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Install OpenPLC Runtime v4 natively on QNX 8.0 (QSTI): apk packages, pinned upstream tag,
# this repository's patches, native build with clang, Python venvs, QNX plugins.conf, the
# HTTPS certificate, the control script and start at boot under slm (ADR 0013). Educational prototype, not for controlling real
# machinery.
#
#   sudo sh port/qnx/install-qnx.sh            install or update (as root on the target; the
#                                              QSTI refuses SSH logins as root, so use sudo)
#   sh port/qnx/install-qnx.sh --dry-run       print every step, change nothing
#   sh port/qnx/install-qnx.sh --plugins-conf <plugins_default.conf>
#                                              print the QNX plugins.conf to stdout
#   sh port/qnx/install-qnx.sh --plugins-first <plugins.conf>
#                                              print it with qnx_resmgr as the first plugin row
#   sh port/qnx/install-qnx.sh --boot-hook add|remove <post_startup.sh>
#                                              print the boot script with our block added/removed
#   sh port/qnx/install-qnx.sh --slm-xml       print the slm supervisor configuration
#   sh port/qnx/install-qnx.sh --patches       only bring the upstream checkout to this repository's
#                                              patch series (reset to the tag when the series changed)
#
# Idempotent: each step checks whether its result is already there and skips it. No
# questions. A failure stops with one sentence naming the cause.
#
# Settings: openplc-qnx.conf next to this script (or OPENPLC_QNX_CONF). The pinned tag and
# commit come from UPSTREAM at the repository root (or OPENPLC_UPSTREAM_FILE).
#
# Every step was first run by hand on the QSTI; results/qnx/ holds the logs.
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
  # OPENPLC_UPSTREAM_FILE picks another pin file (scripts/qnx-upstream-next.sh, ADR 0034).
  pin=${OPENPLC_UPSTREAM_FILE:-$ROOT/UPSTREAM}
  [ -r "$pin" ] || fail "UPSTREAM pin file not found: $pin"
  UP_URL=$(sed -n 's/^url=//p' "$pin" | head -n 1)
  UP_TAG=$(sed -n 's/^tag=//p' "$pin" | head -n 1)
  UP_COMMIT=$(sed -n 's/^commit=//p' "$pin" | head -n 1)
  [ -n "$UP_URL" ] && [ -n "$UP_TAG" ] && [ -n "$UP_COMMIT" ] || fail "UPSTREAM lacks url, tag or commit"
  # Optional: a folder (next to the pin file) of patches only this tag needs, applied after patches/*.patch.
  UP_EXTRA=$(sed -n 's/^extra_patches=//p' "$pin" | head -n 1)
  [ -z "$UP_EXTRA" ] || UP_EXTRA=$(cd "$(dirname "$pin")" && pwd)/$UP_EXTRA
  QNX_RESMGR_SO="$OPENPLC_PORT_DIR/plugins/qnx_resmgr/libqnx_resmgr.so"
  QNX_RESMGR_JSON="$OPENPLC_PORT_DIR/plugins/qnx_resmgr/qnx_resmgr.json"
  export QNX_RESMGR_SO QNX_RESMGR_JSON
}

# plugins_conf FILE: rewrite upstream plugins_default.conf for QNX. Plugins listed in
# OPENPLC_PLUGINS_ENABLED get enabled=1, the rest enabled=0, and the native qnx_resmgr
# plugin is added as the first plugin row (format: name,path,enabled,type,config_path[,venv_path]).
plugins_conf() {
  [ -r "$1" ] || fail "plugin defaults not found: $1"
  awk -F, -v OFS=, -v on=" ${OPENPLC_PLUGINS_ENABLED:-} " '
    /^[[:space:]]*(#|$)/ { print; next }
    { $3 = (index(on, " " $1 " ") ? 1 : 0); print }' "$1" | resmgr_first
}

# resmgr_first: print the plugins.conf read from stdin with the qnx_resmgr row as the first plugin
# row. The core starts and stops plugins in file order, and qnx_resmgr's stop disarms the scan
# watchdog: listed after modbus_slave, whose stop may wait up to 15 s, a REST STOP tripped the
# watchdog and the core was killed and restarted RUNNING (ADR 0046). An existing row is kept as it
# is (an upload may have changed its enabled field); with none, a new one is made. Idempotent.
RESMGR_NOTE="# QNX port: qnx_resmgr comes first, so it stops first and disarms the scan watchdog (ADR 0046)."
resmgr_first() {
  if case " ${OPENPLC_PLUGINS_ENABLED:-} " in *" qnx_resmgr "*) true ;; *) false ;; esac; then en=1; else en=0; fi
  awk -v note="$RESMGR_NOTE" \
      -v made="qnx_resmgr,${QNX_RESMGR_SO:-},$en,1,${QNX_RESMGR_JSON:-}," '
    /^qnx_resmgr,/ { row = $0; next }
    /^# QNX port:/ { next }
    { line[++n] = $0 }
    END {
      if (row == "") row = made
      for (i = 1; i <= n; i++) {
        if (!done && line[i] !~ /^[[:space:]]*(#|$)/) { print note; print row; done = 1 }
        print line[i]
      }
      if (!done) { print note; print row }
    }'
}

HOOK_BEGIN="# >>> openplc-qnx autostart (install-qnx.sh, ADR 0013)"
HOOK_END="# <<< openplc-qnx autostart"

# boot_hook add|remove FILE: print FILE without our marked block; for add, put the block back
# before the script's last top-level 'exit' line (the QSTI post_startup.sh ends with 'exit 0'),
# or at the end when there is none. Running it twice gives the same file.
boot_hook() {
  awk -v mode="$1" -v b="$HOOK_BEGIN" -v e="$HOOK_END" -v ctl=/usr/bin/openplc-ctl '
    $0 == b { skip = 1; next }
    skip { if ($0 == e) skip = 0; next }
    { line[++n] = $0 }
    END {
      at = n + 1
      if (mode == "add") for (i = n; i > 0; i--) if (line[i] ~ /^exit([ \t]|$)/) { at = i; break }
      for (i = 1; i <= n + 1; i++) {
        if (mode == "add" && i == at) {
          print b
          print "[ ! -x " ctl " ] || " ctl " boot || echo \"openplc-qnx: autostart failed\""
          print e
        }
        if (i <= n) print line[i]
      }
    }' "$2"
}

# slm_xml: configuration for our own slm instance. The REST server in the foreground (openplc-ctl
# run) and, with OPENPLC_WATCHDOG=yes, the heartbeat watchdog (openplc-ctl watchdog, ADR 0040); slm
# restarts either when it dies (OPENPLC_SLM_OPTS).
slm_xml() {
  cat <<XML
<SLM:system>
  <!-- Written by install-qnx.sh (openplc-qnx, ADR 0013). Change openplc-qnx.conf, then reinstall. -->
  <SLM:component name="$OPENPLC_SERVICE">
    <SLM:command>/usr/bin/openplc-ctl</SLM:command>
    <SLM:args>run</SLM:args>
  </SLM:component>
XML
  [ "${OPENPLC_WATCHDOG:-no}" = yes ] && cat <<XML
  <SLM:component name="$OPENPLC_WD_NAME">
    <SLM:command>/usr/bin/openplc-ctl</SLM:command>
    <SLM:args>watchdog</SLM:args>
  </SLM:component>
XML
  echo "</SLM:system>"
}

need_target() {
  [ "$(uname -s)" = QNX ] || fail "this installer runs on QNX only (uname -s is $(uname -s))"
  [ "$(id -u)" = 0 ] || fail "run as root (sudo sh $0): the PLC core needs SCHED_FIFO and mlockall"
}

step_packages() {
  say "apk packages: $OPENPLC_APK_PACKAGES"
  missing=""
  for p in $OPENPLC_APK_PACKAGES; do
    apk info -e "$p" >/dev/null 2>&1 || missing="$missing $p"
  done
  if [ -z "$missing" ]; then echo "    already installed"; return 0; fi
  # A fresh QSTI has no index cached for the online repositories.
  run apk update || fail "apk update failed; check the guest's network"
  # shellcheck disable=SC2086
  run apk add $missing || fail "apk could not install:$missing"
}

step_upstream() {
  say "upstream $UP_TAG into $OPENPLC_PREFIX"
  # While the service runs, its user owns the install root and core (OPENPLC_SERVICE_OWN_DIRS,
  # ADR 0035), and git refuses a repository another user owns. Take them back for root here;
  # openplc-ctl hands them over again at the next start.
  for d in ${OPENPLC_SERVICE_OWN_DIRS:-}; do
    if [ -e "$OPENPLC_PREFIX/$d" ]; then run chown 0:0 "$OPENPLC_PREFIX/$d"; fi
  done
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

# step_port_dir: the patches, the plugin and the control script are used from OPENPLC_PORT_DIR,
# so a repository cloned anywhere (a reader's ~/openplc-qnx) is copied there first. The copy is
# refreshed on every run, so a pull followed by the installer brings in new patches.
step_port_dir() {
  say "this repository into $OPENPLC_PORT_DIR"
  if [ -d "$OPENPLC_PORT_DIR" ] && [ "$(cd "$OPENPLC_PORT_DIR" && pwd -P)" = "$(cd "$ROOT" && pwd -P)" ]; then
    echo "    already there"; return 0
  fi
  run rm -rf "$OPENPLC_PORT_DIR.new"
  run mkdir -p "$OPENPLC_PORT_DIR.new"
  run cp -R "$ROOT/." "$OPENPLC_PORT_DIR.new/" || fail "could not copy $ROOT to $OPENPLC_PORT_DIR.new"
  run rm -rf "$OPENPLC_PORT_DIR"
  run mv "$OPENPLC_PORT_DIR.new" "$OPENPLC_PORT_DIR"
  [ "$DRY" = 1 ] || echo "    copied from $ROOT"
}

step_patches() {
  say "patches from $OPENPLC_PORT_DIR/patches"
  set -- "$OPENPLC_PORT_DIR"/patches/*.patch
  if [ ! -e "$1" ]; then echo "    none"; return 0; fi
  if [ -n "$UP_EXTRA" ]; then
    [ -e "$(set -- "$UP_EXTRA"/*.patch; echo "$1")" ] || fail "no patches in $UP_EXTRA"
    echo "    and $UP_EXTRA for $UP_TAG"
    set -- "$@" "$UP_EXTRA"/*.patch
  fi
  if [ "$DRY" = 0 ]; then
    applied=$(git -C "$OPENPLC_PREFIX" rev-list --count "$UP_TAG..HEAD") \
      || fail "cannot count the patches already applied in $OPENPLC_PREFIX"
    if [ "$applied" = "$#" ]; then echo "    already applied"; return 0; fi
    # A different series (a patch added or dropped) goes onto a clean tag, not on top of the old one.
    git -C "$OPENPLC_PREFIX" -c user.name=openplc-qnx -c user.email=openplc-qnx@localhost \
      am --abort >/dev/null 2>&1 || true
    if [ "$applied" != 0 ]; then
      echo "    $applied applied, the repository has $#: back to $UP_TAG first"
      git -C "$OPENPLC_PREFIX" reset --quiet --hard "$UP_TAG" || fail "could not reset $OPENPLC_PREFIX to $UP_TAG"
    fi
  fi
  run git -C "$OPENPLC_PREFIX" -c user.name=openplc-qnx -c user.email=openplc-qnx@localhost \
    am --quiet --committer-date-is-author-date "$@" || fail "a patch did not apply cleanly on $UP_TAG"
}

step_build() {
  say "native build (CC=$OPENPLC_CC CXX=$OPENPLC_CXX)"
  run env CC="$OPENPLC_CC" CXX="$OPENPLC_CXX" cmake -S "$OPENPLC_PREFIX" -B "$OPENPLC_PREFIX/build" \
    || fail "cmake configure failed; see the output above"
  run cmake --build "$OPENPLC_PREFIX/build" -j "$(nproc)" || fail "the core build failed; see the output above"
  run make -C "$OPENPLC_PORT_DIR/plugins/qnx_resmgr" OPENPLC_SRC="$OPENPLC_PREFIX" CC="$OPENPLC_CC" \
    libqnx_resmgr.so tests/notify || fail "the qnx_resmgr plugin build failed"
  run make -C "$OPENPLC_PORT_DIR/port/qnx/watchdog" CC="$OPENPLC_CC" || fail "the openplc-wd watchdog build failed"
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
    run sh -c 'cd "$1" && bash scripts/manage_plugin_venvs.sh create "$2"' sh "$OPENPLC_PREFIX" "$p" \
      || fail "could not create the venv for plugin $p"
  done
}

# psutil from the QNX package cannot create a Process on QNX 8.0 (psutil-qnx.patch lists the
# bugs). Upstream's runtime manager needs it, so the venv gets a patched private copy; the
# system package is left alone.
step_psutil() {
  say "psutil for the runtime manager"
  # The last lines fake a process that has gone (ESRCH on its /proc read): psutil must say
  # NoSuchProcess. An older patched copy fails here and is replaced.
  check='import os, psutil
p = psutil.Process(os.getpid()); p.create_time(); p.ppid(); p.cpu_times()
def gone(self, path): raise ProcessLookupError(3, "No such process", path)
type(p._proc)._readfile = gone
try: p._proc.cmdline()
except psutil.NoSuchProcess: pass'
  if [ "$DRY" = 1 ]; then echo "    [dry-run] patch a copy of psutil into the venv when needed"; return 0; fi
  if "$OPENPLC_VENV/bin/python3" -c "$check" >/dev/null 2>&1; then echo "    works as installed"; return 0; fi
  src=$(python3 -c 'import os, psutil; print(os.path.dirname(psutil.__file__))') \
    || fail "python3-psutil is not installed"
  site=$("$OPENPLC_VENV/bin/python3" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
  rm -rf "$site/psutil"
  cp -R "$src" "$site/psutil" || fail "could not copy psutil into $site"
  (cd "$site" && patch -p1 < "$HERE/psutil-qnx.patch" >/dev/null) \
    || fail "psutil-qnx.patch does not apply to the installed psutil (version changed?)"
  "$OPENPLC_VENV/bin/python3" -c "$check" || fail "psutil still fails after psutil-qnx.patch"
  echo "    patched copy in $site/psutil"
}

# The runtime makes its HTTPS certificate with `openssl req ... -addext`, and that option
# makes the QSTI's openssl command crash (SIGSEGV), so the installer writes the same
# certificate first, with the subjectAltName in a config file. The runtime keeps an
# existing pair.
step_cert() {
  say "HTTPS certificate"
  cert="$OPENPLC_PREFIX/webserver/certOPENPLC.pem"
  key="$OPENPLC_PREFIX/webserver/keyOPENPLC.pem"
  if [ -s "$cert" ] && [ -s "$key" ]; then echo "    already there"; return 0; fi
  if [ "$DRY" = 1 ]; then echo "    [dry-run] openssl req -x509 -config <subjectAltName localhost, 127.0.0.1>"; return 0; fi
  cnf=$(mktemp /tmp/openplc-cert.XXXXXX)
  printf '%s\n' '[req]' 'distinguished_name=dn' 'x509_extensions=v3' 'prompt=no' '[dn]' 'CN=localhost' \
    '[v3]' 'subjectAltName=DNS:localhost,IP:127.0.0.1' > "$cnf"
  if ! openssl req -x509 -newkey rsa:4096 -sha256 -nodes -keyout "$key" -out "$cert" -days 36500 \
      -config "$cnf" >/dev/null 2>&1; then
    rm -f "$cnf" "$cert" "$key"; fail "openssl could not make the HTTPS certificate"
  fi
  rm -f "$cnf"
  chmod 0600 "$key"
}

step_config() {
  say "data directories, plugins.conf and control script"
  run mkdir -p "$OPENPLC_PERSISTENT_DATA_DIR" "$OPENPLC_STATE_DIR"
  # Only when missing: a program upload rewrites plugins.conf to enable what the program uses.
  # An existing file keeps its rows; only qnx_resmgr moves to the front (ADR 0046). cat > keeps
  # the file's owner, which the non-root service needs to write it on upload.
  if [ -f "$OPENPLC_PREFIX/plugins.conf" ] && [ "$DRY" = 0 ]; then
    resmgr_first < "$OPENPLC_PREFIX/plugins.conf" > "$OPENPLC_PREFIX/plugins.conf.new"
    cat "$OPENPLC_PREFIX/plugins.conf.new" > "$OPENPLC_PREFIX/plugins.conf"
    rm -f "$OPENPLC_PREFIX/plugins.conf.new"
    echo "    plugins.conf already there; qnx_resmgr listed first"
  elif [ -f "$OPENPLC_PREFIX/plugins.conf" ]; then
    echo "    [dry-run] list qnx_resmgr first in $OPENPLC_PREFIX/plugins.conf"
  elif [ "$DRY" = 0 ]; then
    plugins_conf "$OPENPLC_PREFIX/plugins_default.conf" > "$OPENPLC_PREFIX/plugins.conf"
  else
    echo "    [dry-run] write $OPENPLC_PREFIX/plugins.conf"
  fi
  run cp "$CONF" /etc/openplc-qnx.conf
  run cp "$HERE/openplc-ctl.sh" /usr/bin/openplc-ctl
  run chmod 0755 /usr/bin/openplc-ctl
  run touch "$OPENPLC_PREFIX/.installed"
}

step_autostart() {
  hook=$OPENPLC_BOOT_HOOK
  if [ "$OPENPLC_AUTOSTART" = yes ]; then mode=add; else mode=remove; fi
  say "start at boot: $mode the slm supervisor block in $hook"
  if [ "$DRY" = 1 ]; then echo "    [dry-run] write $OPENPLC_SLM_CFG and $hook"; return 0; fi
  [ -f "$hook" ] || fail "boot script not found: $hook (set OPENPLC_BOOT_HOOK in openplc-qnx.conf)"
  if [ "$mode" = add ]; then
    before=$(cat "$OPENPLC_SLM_CFG" 2>/dev/null || true)
    slm_xml > "$OPENPLC_SLM_CFG"
    # A running slm keeps the components it read at start (ADR 0040).
    if [ -e "$OPENPLC_SLM_DEV" ] && [ "$before" != "$(cat "$OPENPLC_SLM_CFG")" ]; then
      echo "    supervisor configuration changed: openplc-ctl reload applies it"
    fi
  else
    rm -f "$OPENPLC_SLM_CFG"
  fi
  boot_hook "$mode" "$hook" > "$hook.openplc-new"
  if [ "$(cat "$hook")" = "$(cat "$hook.openplc-new")" ]; then
    rm -f "$hook.openplc-new"; echo "    boot script already up to date"; return 0
  fi
  # The image ships the script read-only (0555). Keep a copy of the original once, then write
  # the new text into the same file so its owner and mode stay.
  [ -f "$hook.openplc-orig" ] || cp -p "$hook" "$hook.openplc-orig"
  chmod u+w "$hook"
  cat "$hook.openplc-new" > "$hook"
  chmod u-w "$hook"
  rm -f "$hook.openplc-new"
}

main() {
  case "${1:-}" in
    --plugins-conf)
      [ $# -eq 2 ] || fail "usage: $0 --plugins-conf <plugins_default.conf>"
      load_conf
      plugins_conf "$2"; return 0 ;;
    --plugins-first)
      [ $# -eq 2 ] || fail "usage: $0 --plugins-first <plugins.conf>"
      load_conf
      resmgr_first < "$2"; return 0 ;;
    --boot-hook)
      case "$#:${2:-}" in 3:add|3:remove) ;; *) fail "usage: $0 --boot-hook add|remove <post_startup.sh>" ;; esac
      boot_hook "$2" "$3"; return 0 ;;
    --slm-xml) load_conf; slm_xml; return 0 ;;
    --patches) load_conf; step_patches; return 0 ;;
    --dry-run) DRY=1 ;;
    "") ;;
    *) fail "unknown option $1 (use --dry-run, --plugins-conf, --plugins-first, --boot-hook, --slm-xml or --patches)" ;;
  esac
  load_conf
  [ "$DRY" = 1 ] || need_target
  step_packages
  step_port_dir
  step_upstream
  step_patches
  step_build
  step_venv
  step_psutil
  step_cert
  step_config
  step_autostart
  say "done. Next: sudo openplc-ctl start, then open https://<guest>:$OPENPLC_HTTPS_PORT"
}

main "$@"
