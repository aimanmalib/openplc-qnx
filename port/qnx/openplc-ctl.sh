#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Start, stop and check OpenPLC Runtime on QNX 8.0 (QSTI). Run as root; the server itself runs as
# OPENPLC_SERVICE_USER (ADR 0035). Educational prototype, not for controlling real machinery.
#
#   openplc-ctl.sh start     start the REST server (it starts and watches the PLC core)
#   openplc-ctl.sh stop      SIGTERM, so the server stops plc_main cleanly; SIGKILL after 30 s
#   openplc-ctl.sh restart
#   openplc-ctl.sh status    exit 0 when the server process is alive and answers /api/version
#   openplc-ctl.sh boot      start the slm supervisor and return (the boot script calls this)
#   openplc-ctl.sh run       run the server in the foreground (what the supervisor starts)
#   openplc-ctl.sh watchdog  run the heartbeat watchdog openplc-wd in the foreground (slm, ADR 0040)
#   openplc-ctl.sh reload    stop the server and our slm, then start slm again with its current file
#   openplc-ctl.sh check LAB [--lang ms]   lab checker (ADR 0044): drive the inputs of a lab's steps
#                            through /dev/openplc and print PASS or FAIL per step. LAB is a demo name
#                            (tank = demo/tank/check.toml) or a path to a .toml lab file
#
# The QSTI has no OpenRC or systemd; QNX's own launcher (slm) starts the image's services
# from a boot file that cannot be changed at run time. When install-qnx.sh has written the
# configuration for a second slm instance (OPENPLC_SLM_CFG, ADR 0013), that instance watches the
# server and restarts it after a crash; start and stop then go through slmctl, so a stop is not
# undone by a restart. Without it the server runs alone. This script also uses QNX tools:
# `ln -sP` adds /run to the process manager's path space (the upstream core keeps its
# sockets in /run/runtime, and / is a read-only boot image), and `on -d` starts the server
# detached from the calling shell. Settings: /etc/openplc-qnx.conf (written by
# install-qnx.sh), or OPENPLC_QNX_CONF.
set -eu

CONF=${OPENPLC_QNX_CONF:-/etc/openplc-qnx.conf}
[ -r "$CONF" ] || { echo "openplc-ctl: settings file not found: $CONF" >&2; exit 1; }
# shellcheck source=/dev/null
. "$CONF"
PATH=/usr/bin:/usr/sbin:/bin:/sbin:/proc/boot:/system/bin
export PATH

PIDFILE=$OPENPLC_STATE_DIR/webserver.pid
WD_PIDFILE=$OPENPLC_STATE_DIR/watchdog.pid
LOG=$OPENPLC_LOG_FILE

fail() { echo "openplc-ctl: $*" >&2; exit 1; }

pid_alive() {
  [ -r "$PIDFILE" ] || return 1
  pid=$(cat "$PIDFILE")
  case "$pid" in ''|*[!0-9]*) return 1 ;; esac
  kill -0 "$pid" 2>/dev/null
}

answers() {
  curl -sk --max-time 5 "https://127.0.0.1:$OPENPLC_HTTPS_PORT/api/version" | grep -q '"version"'
}

need_root() {
  [ "$(id -u)" = 0 ] || fail "run as root (sudo): it sets up /run and the service user's files"
  [ -f "$OPENPLC_PREFIX/.installed" ] || fail "not installed; run install-qnx.sh first"
}

# The supervisor is configured when the installer wrote its file, and running when its
# resource manager path exists.
supervised() { [ "${OPENPLC_AUTOSTART:-no}" = yes ] && [ -r "${OPENPLC_SLM_CFG:-}" ]; }
supervisor_up() { [ -e "$OPENPLC_SLM_DEV" ]; }
slm_cmd() { slmctl -n "$OPENPLC_SLM_DEV" "$1 $OPENPLC_SERVICE"; }

# Start our slm instance detached (it starts the server itself) and return at once.
ctl_boot() {
  need_root
  supervised || fail "no supervisor configured (OPENPLC_AUTOSTART=yes and $OPENPLC_SLM_CFG)"
  if supervisor_up; then echo "supervisor already running ($OPENPLC_SLM_DEV)"; return 0; fi
  # shellcheck disable=SC2086  # OPENPLC_SLM_OPTS is a list of options
  on -d slm -n "$OPENPLC_SLM_DEV" $OPENPLC_SLM_OPTS "$OPENPLC_SLM_CFG" < /dev/null > /dev/null 2>&1 \
    || fail "could not start slm"
  echo "supervisor started ($OPENPLC_SLM_DEV)"
}

# The server in the foreground. The pid file always names the server process (as root this shell
# becomes the server; as nonroot the child of `on` writes it). Output goes to the log.
ctl_run() {
  need_root
  # /run is not on disk in QNX: link it in the process manager's path space for this boot.
  [ -e /run ] || ln -sP "$OPENPLC_RUN_LINK_TARGET" /run || fail "could not link /run to $OPENPLC_RUN_LINK_TARGET"
  mkdir -p "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR" "$OPENPLC_STATE_DIR" "$(dirname "$LOG")"
  # The database holds the users' password hashes; upstream creates it mode 0644 (ADR 0041).
  chmod "${OPENPLC_DATA_DIR_MODE:-0700}" "$OPENPLC_PERSISTENT_DATA_DIR" || fail "could not chmod $OPENPLC_PERSISTENT_DATA_DIR"
  # Upstream's webserver/config.py reads both; without them it keeps its database in /run.
  export OPENPLC_RUNTIME_DIR OPENPLC_PERSISTENT_DATA_DIR
  # Crash reports (ADR 0054): a Python stack in the log on a fatal signal; a core file only when the
  # conf raises the limit (slm starts us with 0; root may raise it, and the server inherits it).
  [ "${OPENPLC_FAULTHANDLER:-yes}" = yes ] && export PYTHONFAULTHANDLER=1
  ulimit -c "${OPENPLC_CORE_LIMIT:-0}" || fail "could not set the core file limit to $OPENPLC_CORE_LIMIT"
  case "${OPENPLC_PY_SELECTOR:-poll}" in
    poll) PYTHONPATH="$OPENPLC_PORT_DIR/port/qnx/python${PYTHONPATH:+:$PYTHONPATH}"; export PYTHONPATH ;;
    default) ;;
    *) fail "OPENPLC_PY_SELECTOR must be poll or default, not $OPENPLC_PY_SELECTOR" ;;
  esac
  echo $$ > "$PIDFILE"
  cd "$OPENPLC_PREFIX"
  case "${OPENPLC_SERVICE_USER:-root}" in
    root) exec "$OPENPLC_VENV/bin/python3" -m webserver.app >> "$LOG" 2>&1 < /dev/null ;;
    nonroot) ;;
    *) fail "OPENPLC_SERVICE_USER must be root or nonroot, not $OPENPLC_SERVICE_USER" ;;
  esac
  hand_over
  # With -A, `on` spawns the command and waits for it (it stays as root, the process slm watches,
  # and ends when the server ends); it does not pass a signal on. So the child, already the
  # service user with only OPENPLC_NONROOT_ABILITIES (plc_main inherits them), writes its own pid
  # and becomes the server: stop and status then talk to the server itself.
  # shellcheck disable=SC2046,SC2016  # one -A option per ability; $$ and $1 belong to the child
  exec on $(ability_opts) -u "$OPENPLC_NONROOT_ID" /bin/sh -c 'echo $$ > "$1"; shift; exec "$@"' sh \
    "$PIDFILE" "$OPENPLC_VENV/bin/python3" -m webserver.app >> "$LOG" 2>&1 < /dev/null
}

# ability_opts [LIST]: one `-A nonroot,allow,inherit,<ability>` per ability (the QSTI's `on` refuses two
# ability names in one list, ADR 0025). Default list: OPENPLC_NONROOT_ABILITIES.
ability_opts() {
  for a in ${1-$OPENPLC_NONROOT_ABILITIES}; do printf -- '-A nonroot,allow,inherit,%s ' "$a"; done
}

# The watchdog in the foreground, as the same user as the server so that its SIGKILL reaches plc_main
# (ADR 0040). Its state file directory belongs to that user; the plant reads the file.
ctl_watchdog() {
  need_root
  [ "${OPENPLC_WATCHDOG:-no}" = yes ] || fail "the watchdog is off (OPENPLC_WATCHDOG in $CONF)"
  bin=$OPENPLC_PORT_DIR/port/qnx/watchdog/openplc-wd
  [ -x "$bin" ] || fail "$bin not built; run install-qnx.sh"
  mkdir -p "$OPENPLC_WD_STATE_DIR" || fail "could not create $OPENPLC_WD_STATE_DIR"
  set -- -n "$OPENPLC_WD_NAME" -t "$OPENPLC_WD_TICK_MS" -m "$OPENPLC_WD_MISSES" \
    -s "$OPENPLC_WD_STATE_DIR/state.json" -p "$OPENPLC_WD_PRIORITY"
  if [ "${OPENPLC_WD_KILL:-no}" = yes ]; then set -- "$@" -k; fi
  mkdir -p "$OPENPLC_STATE_DIR"
  # As for the server: `on` does not pass a signal on, so the watchdog writes its own pid and reload
  # ends it by that pid (an old one left running would keep the name, and the new one could not attach).
  wrap='echo $$ > "$1"; shift; exec "$@"'
  case "${OPENPLC_SERVICE_USER:-root}" in
    root) exec /bin/sh -c "$wrap" sh "$WD_PIDFILE" "$bin" "$@" >> "$LOG" 2>&1 < /dev/null ;;
    nonroot) chown "$OPENPLC_NONROOT_ID" "$OPENPLC_WD_STATE_DIR" || fail "could not chown $OPENPLC_WD_STATE_DIR"
      touch "$LOG" "$WD_PIDFILE" && chown "$OPENPLC_NONROOT_ID" "$LOG" "$WD_PIDFILE" || fail "could not chown $LOG"
      # shellcheck disable=SC2046  # one -A option per ability
      exec on $(ability_opts "$OPENPLC_WD_ABILITIES") -u "$OPENPLC_NONROOT_ID" /bin/sh -c "$wrap" sh \
        "$WD_PIDFILE" "$bin" "$@" >> "$LOG" 2>&1 < /dev/null ;;
    *) fail "OPENPLC_SERVICE_USER must be root or nonroot, not $OPENPLC_SERVICE_USER" ;;
  esac
}

# End the watchdog started by the supervisor (SIGTERM: it writes "off" to its state file). One started
# by an older openplc-ctl has no pid file; it is found by its exact program path.
stop_watchdog() {
  bin=$OPENPLC_PORT_DIR/port/qnx/watchdog/openplc-wd
  pids="$(cat "$WD_PIDFILE" 2>/dev/null || true) $(pidin -f an | awk -v b="$bin" '$2 == b { print $1 }')"
  live=""
  for pid in $pids; do
    case "$pid" in *[!0-9]*) continue ;; esac
    if kill -TERM "$pid" 2>/dev/null; then live="$live $pid"; fi
  done
  i=0
  for pid in $live; do
    while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 10 ]; do sleep 1; i=$((i + 1)); done
    if kill -0 "$pid" 2>/dev/null; then kill -KILL "$pid" 2>/dev/null || true; fi
  done
  rm -f "$WD_PIDFILE"
}

# Restart our slm so it reads OPENPLC_SLM_CFG again (a running slm keeps the components it started
# with): stop the server and the watchdog through it, end it, then boot and wait as start does.
ctl_reload() {
  need_root
  supervised || fail "no supervisor configured (OPENPLC_AUTOSTART=yes and $OPENPLC_SLM_CFG)"
  ctl_stop
  if supervisor_up; then
    slmctl -n "$OPENPLC_SLM_DEV" "stop ${OPENPLC_WD_NAME:-openplc-wd}" > /dev/null 2>&1 || true
    stop_watchdog
    # Our instance only: the image's own slm runs under another name (/dev/slm-init).
    for pid in $(pidin -f aA | awk -v dev="$OPENPLC_SLM_DEV" '$2 ~ /slm$/ && index($0, " -n " dev " ") { print $1 }'); do
      kill -TERM "$pid" 2>/dev/null || true
    done
    i=0
    while supervisor_up && [ "$i" -lt 15 ]; do sleep 1; i=$((i + 1)); done
    if supervisor_up; then fail "slm $OPENPLC_SLM_DEV did not end"; fi
  fi
  stop_watchdog
  ctl_start
}

# hand_over: give the service user what the server writes: its pid file, the data directories, the log, and
# the paths under OPENPLC_PREFIX in OPENPLC_SERVICE_WRITABLE (a program upload compiles into
# them; the TLS key stays mode 0600, now the user's), and the directories in OPENPLC_SERVICE_OWN_DIRS
# without their contents. Done at every start, so a reinstall or
# rebuild as root cannot leave a root-owned file behind. The rest of the install stays root's.
hand_over() {
  owner=$OPENPLC_NONROOT_ID
  chown "$owner" "$PIDFILE" || fail "could not chown $PIDFILE"
  chown -R "$owner" "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR" || fail "could not chown the data directories"
  touch "$LOG" && chown "$owner" "$LOG" || fail "could not chown $LOG"
  for p in $OPENPLC_SERVICE_WRITABLE; do
    [ -e "$OPENPLC_PREFIX/$p" ] || continue
    chown -R "$owner" "$OPENPLC_PREFIX/$p" || fail "could not chown $OPENPLC_PREFIX/$p"
  done
  for d in ${OPENPLC_SERVICE_OWN_DIRS:-}; do
    chown "$owner" "$OPENPLC_PREFIX/$d" || fail "could not chown $OPENPLC_PREFIX/$d"
  done
}

ctl_start() {
  need_root
  if pid_alive; then echo "already running (pid $(cat "$PIDFILE"))"; return 0; fi
  if supervised && supervisor_up; then
    slm_cmd start > /dev/null || fail "slmctl could not start $OPENPLC_SERVICE"
  elif supervised; then
    ctl_boot > /dev/null
  else
    # No supervisor: run detached from the caller's terminal.
    on -d "$0" run < /dev/null > /dev/null 2>&1 || fail "on -d could not start the server"
  fi
  i=0
  while [ "$i" -lt "$OPENPLC_START_TIMEOUT" ]; do
    if answers; then echo "started (pid $(cat "$PIDFILE")); https://<guest>:$OPENPLC_HTTPS_PORT"; return 0; fi
    # Give the supervisor or on -d a few seconds to write the pid file before judging.
    [ "$i" -lt 5 ] || pid_alive || fail "the server exited during start; see $LOG"
    sleep 1; i=$((i + 1))
  done
  fail "the server did not answer within $OPENPLC_START_TIMEOUT s; see $LOG"
}

ctl_stop() {
  [ "$(id -u)" = 0 ] || fail "run as root (sudo)"
  # Through the supervisor first, so it does not restart what we stop.
  if supervisor_up; then slm_cmd stop > /dev/null || echo "slmctl stop failed; stopping directly" >&2; fi
  if ! pid_alive; then echo "not running"; rm -f "$PIDFILE"; return 0; fi
  pid=$(cat "$PIDFILE")
  kill -TERM "$pid" 2>/dev/null || true
  i=0
  while kill -0 "$pid" 2>/dev/null && [ "$i" -lt 30 ]; do sleep 1; i=$((i + 1)); done
  if kill -0 "$pid" 2>/dev/null; then
    kill -KILL "$pid"
    echo "stopped (SIGKILL after 30 s)"
  else
    echo "stopped"
  fi
  rm -f "$PIDFILE"
}

ctl_status() {
  how=""
  supervisor_up && how=", supervised by slm $OPENPLC_SLM_DEV"
  if pid_alive && answers; then
    echo "running (pid $(cat "$PIDFILE")$how)"
  elif pid_alive; then
    echo "starting or not answering (pid $(cat "$PIDFILE"))"; return 1
  else
    echo "stopped"; return 1
  fi
}

# The lab checker. Writing PLC inputs needs root while /dev/openplc is mode 0660 (the checker says so).
ctl_check() {
  lab=${1:-}
  [ -n "$lab" ] || fail "usage: openplc-ctl check <lab|file.toml> [--lang ms]   (for example: check tank)"
  shift
  case "$lab" in
    *.toml) file=$lab ;;
    *[!A-Za-z0-9_-]*) fail "a lab name may only use letters, digits, '_' and '-'" ;;
    *) file=$OPENPLC_PORT_DIR/demo/$lab/check.toml ;;
  esac
  [ -r "$file" ] || fail "no lab file: $file"
  # ${1+"$@"}: the QSTI ksh stops on a bare "$@" with no arguments under set -u.
  exec python3 "$OPENPLC_PORT_DIR/port/qnx/labcheck.py" "$file" ${1+"$@"}
}

# Function names carry a prefix: /bin/sh on the QSTI is ksh, where `stop` is a built-in alias.
case "${1:-}" in
  start) ctl_start ;;
  stop) ctl_stop ;;
  restart) ctl_stop; ctl_start ;;
  status) ctl_status ;;
  boot) ctl_boot ;;
  run) ctl_run ;;
  watchdog) ctl_watchdog ;;
  reload) ctl_reload ;;
  check) shift; ctl_check ${1+"$@"} ;;
  *) echo "usage: $0 start|stop|restart|status|boot|run|watchdog|reload|check LAB" >&2; exit 2 ;;
esac
