#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Start, stop and check OpenPLC Runtime on QNX 8.0 (QSTI). Run as root. Educational prototype,
# not for controlling real machinery.
#
#   openplc-ctl.sh start     start the REST server (it starts and watches the PLC core)
#   openplc-ctl.sh stop      SIGTERM, so the server stops plc_main cleanly; SIGKILL after 30 s
#   openplc-ctl.sh restart
#   openplc-ctl.sh status    exit 0 when the server process is alive and answers /api/version
#   openplc-ctl.sh boot      start the slm supervisor and return (the boot script calls this)
#   openplc-ctl.sh run       run the server in the foreground (what the supervisor starts)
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
  [ "$(id -u)" = 0 ] || fail "run as root (sudo): the PLC core needs SCHED_FIFO and mlockall"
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

# The server in the foreground. It writes its pid and becomes the server (exec), so the pid
# file names the server process. Output goes to the log.
ctl_run() {
  need_root
  # /run is not on disk in QNX: link it in the process manager's path space for this boot.
  [ -e /run ] || ln -sP "$OPENPLC_RUN_LINK_TARGET" /run || fail "could not link /run to $OPENPLC_RUN_LINK_TARGET"
  mkdir -p "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR" "$OPENPLC_STATE_DIR" "$(dirname "$LOG")"
  # Upstream's webserver/config.py reads both; without them it keeps its database in /run.
  export OPENPLC_RUNTIME_DIR OPENPLC_PERSISTENT_DATA_DIR
  echo $$ > "$PIDFILE"
  cd "$OPENPLC_PREFIX"
  exec "$OPENPLC_VENV/bin/python3" -m webserver.app >> "$LOG" 2>&1 < /dev/null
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

# Function names carry a prefix: /bin/sh on the QSTI is ksh, where `stop` is a built-in alias.
case "${1:-}" in
  start) ctl_start ;;
  stop) ctl_stop ;;
  restart) ctl_stop; ctl_start ;;
  status) ctl_status ;;
  boot) ctl_boot ;;
  run) ctl_run ;;
  *) echo "usage: $0 start|stop|restart|status|boot|run" >&2; exit 2 ;;
esac
