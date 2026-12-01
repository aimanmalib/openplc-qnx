#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Start, stop and check OpenPLC Runtime on QNX 8.0 (QSTI). Run as root. Educational prototype,
# not for controlling real machinery.
#
#   openplc-ctl.sh start     start the REST server (it starts and watches the PLC core)
#   openplc-ctl.sh stop      SIGTERM, so the server stops plc_main cleanly; SIGKILL after 30 s
#   openplc-ctl.sh restart
#   openplc-ctl.sh status    exit 0 when the server process is alive and answers /api/version
#
# The QSTI has no OpenRC or systemd; QNX's own launcher (slm) starts the image's services
# from a boot file that cannot be changed at run time. This script uses QNX tools instead:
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

ctl_start() {
  [ "$(id -u)" = 0 ] || fail "run as root (sudo): the PLC core needs SCHED_FIFO and mlockall"
  [ -f "$OPENPLC_PREFIX/.installed" ] || fail "not installed; run install-qnx.sh first"
  if pid_alive; then echo "already running (pid $(cat "$PIDFILE"))"; return 0; fi
  # /run is not on disk in QNX: link it in the process manager's path space for this boot.
  [ -e /run ] || ln -sP "$OPENPLC_RUN_LINK_TARGET" /run || fail "could not link /run to $OPENPLC_RUN_LINK_TARGET"
  mkdir -p "$OPENPLC_RUNTIME_DIR" "$OPENPLC_PERSISTENT_DATA_DIR" "$OPENPLC_STATE_DIR" "$(dirname "$LOG")"
  # Upstream's webserver/config.py reads both; without them it keeps its database in /run.
  export OPENPLC_RUNTIME_DIR OPENPLC_PERSISTENT_DATA_DIR
  # The inner shell writes its own pid and then becomes the server (exec), so the pid file
  # names the server process. Output goes to the log; nothing stays on the caller's terminal.
  # shellcheck disable=SC2016  # $$ and $1..$4 expand in the inner shell
  on -d /bin/sh -c 'echo $$ > "$1"; cd "$2" && exec "$3/bin/python3" -m webserver.app >> "$4" 2>&1 < /dev/null' \
    sh "$PIDFILE" "$OPENPLC_PREFIX" "$OPENPLC_VENV" "$LOG" \
    || fail "on -d could not start the server"
  i=0
  while [ "$i" -lt "$OPENPLC_START_TIMEOUT" ]; do
    if answers; then echo "started (pid $(cat "$PIDFILE")); https://<guest>:$OPENPLC_HTTPS_PORT"; return 0; fi
    pid_alive || fail "the server exited during start; see $LOG"
    sleep 1; i=$((i + 1))
  done
  fail "the server did not answer within $OPENPLC_START_TIMEOUT s; see $LOG"
}

ctl_stop() {
  [ "$(id -u)" = 0 ] || fail "run as root (sudo)"
  if ! pid_alive; then echo "not running"; rm -f "$PIDFILE"; return 0; fi
  pid=$(cat "$PIDFILE")
  kill -TERM "$pid"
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
  if pid_alive && answers; then
    echo "running (pid $(cat "$PIDFILE"))"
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
  *) echo "usage: $0 start|stop|restart|status" >&2; exit 2 ;;
esac
