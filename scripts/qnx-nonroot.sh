#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Without root (stretch R4, ADR 0025): run the installed runtime on the target as an unprivileged
# user ID with QNX abilities given by `on -A`, and find the smallest set it needs. Six cases: no
# abilities, every ability in OPENPLC_NONROOT_ABILITIES, and that set with each ability left out once.
# Each case stops the root service, starts the REST server (which starts plc_main) with
# `on -u OPENPLC_NONROOT_ID`, waits until the core reports RUNNING, records the process user IDs, the core
# state, whether the REST server answers, /dev/openplc/status and the runtime's own lines about priority, mlockall, /dev/openplc and
# the Modbus port, then stops it. Afterwards the root service is started again.
# Writes results/qnx/tanpa-root.log with the standard header.
#
#   scripts/qnx-nonroot.sh             run on the target
#   scripts/qnx-nonroot.sh --cases     print each case's `on` options and exit (no target needed)
#
# The case does not change the install: its database copy lives in a scratch directory, /run/runtime
# is handed to the user for the case and back to root after it, and the TLS key is made readable
# to the user's group for the case and set back to root 0600 after it.
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

# cases: one line per case, "<name>|<on options>". Each ability gets its own -A option: the
# QSTI's `on` refuses a second ability name in one comma list ("malformed ability spec").
cases() {
  local all=() a b opts
  read -r -a all <<< "$OPENPLC_NONROOT_ABILITIES"
  echo "none|"
  opts=""
  for a in "${all[@]}"; do opts+="-A nonroot,allow,inherit,$a "; done
  echo "all|${opts% }"
  for b in "${all[@]}"; do
    opts=""
    for a in "${all[@]}"; do [ "$a" = "$b" ] || opts+="-A nonroot,allow,inherit,$a "; done
    echo "without $b|${opts% }"
  done
}

if [ "${1:-}" = --cases ]; then cases; exit 0; fi
[ $# -eq 0 ] || die "usage: $0 [--cases]"

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/tanpa-root.log"

# target_part: the sh script run as root on the target. Settings come from the host's port conf,
# so the case does not depend on what the installed /etc/openplc-qnx.conf already carries.
target_part() {
  echo "U='$OPENPLC_NONROOT_ID'; PREFIX='$OPENPLC_PREFIX'; VENV='$OPENPLC_VENV'; RUN='$OPENPLC_RUNTIME_DIR'; HTTPS='$OPENPLC_HTTPS_PORT'"
  echo "KEY='$OPENPLC_PREFIX/webserver/keyOPENPLC.pem'; SRCDATA='$OPENPLC_PERSISTENT_DATA_DIR'"
  echo "set --"
  while IFS='|' read -r name opts; do echo "set -- \"\$@\" '$name' '$opts'"; done < <(cases)
  cat <<'R'
W=/data/var/openplc-nonroot
uid=${U%%:*}; gid=${U##*:}
restore() {
  chown 0:0 "$KEY"; chmod 0600 "$KEY"
  rm -f "$RUN"/*; chown 0:0 "$RUN"
}
trap restore EXIT
mine() { pidin -F "%a %U" | awk -v u="$uid" '$2 == u { print $1 }' | sort -u; }
stop_mine() {
  p=$(mine); [ -n "$p" ] || return 0
  # shellcheck disable=SC2086
  kill -TERM $p 2>/dev/null; i=0
  while [ -n "$(mine)" ] && [ "$i" -lt 20 ]; do sleep 1; i=$((i + 1)); done
  p=$(mine); [ -z "$p" ] || kill -KILL $p 2>/dev/null
}
# The core's socket takes one client (the REST server), so the state comes from the runtime log
# and from /dev/openplc/status, read as root (the files are root 0440 whoever attaches them).
core_state() { grep -o 'PLC State: [A-Z_]*' "$W/run.log" | tail -n 1 | sed 's/PLC State: //'; }
devfs() { sed -n "s/^$1=//p" /dev/openplc/status 2>/dev/null; }

echo "> openplc-ctl stop"; openplc-ctl stop
n=0
while [ $# -ge 2 ]; do
  name=$1; opts=$2; shift 2; n=$((n + 1))
  echo; echo "## case $n: $name"
  echo "> on ${opts:+$opts }-u $U python3 -m webserver.app"
  rm -rf "$W"; mkdir -p "$W/data"
  cp -p "$SRCDATA/.env" "$SRCDATA/restapi.db" "$W/data/"
  rm -f "$RUN"/*; chown -R "$U" "$W" "$RUN"
  chgrp "$gid" "$KEY"; chmod 0640 "$KEY"
  cd "$PREFIX"
  # shellcheck disable=SC2086  # opts is a list of options
  on -d $opts -u "$U" -e OPENPLC_RUNTIME_DIR="$RUN" -e OPENPLC_PERSISTENT_DATA_DIR="$W/data" \
    "$VENV/bin/python3" -m webserver.app > "$W/run.log" 2>&1 < /dev/null
  i=0
  while [ "$i" -lt 40 ]; do
    [ "$(core_state)" = RUNNING ] && break
    [ -n "$(mine)" ] || break
    sleep 1; i=$((i + 1))
  done
  sleep 5
  echo "processes (pid, name, real user ID):"
  pidin -F "%a %N %U" | awk -v u="$uid" '$3 == u' | sort -u | sed 's/^/  /'
  echo "processes of the runtime running as root: $(pidin -F "%N %U" | awk '($1 == "plc_main" || $1 == "python3") && $2 == 0' | wc -l | tr -d ' ')"
  echo "core state (runtime log): $(core_state)"
  echo "REST server answers /api/version: $(curl -sk --max-time 5 "https://127.0.0.1:$HTTPS/api/version" | grep -q '"version"' && echo yes || echo no)"
  c1=$(devfs cycles); sleep 2; c2=$(devfs cycles)
  if [ -e /dev/openplc/status ]; then
    adv=no; [ -n "$c1" ] && [ -n "$c2" ] && [ "$c2" -gt "$c1" ] && adv=yes
    echo "/dev/openplc/status: plc=$(devfs plc), cycle count advancing: $adv"
  else
    echo "/dev/openplc/status: not attached"
  fi
  echo "runtime log:"
  grep -E "SCHED_FIFO|mlockall|/dev/openplc|QNX_RESMGR\] (could|failed|resmgr)|MODBUS_SLAVE\] Server|bind|Permission denied|Operation not permitted" "$W/run.log" \
    | grep -v "IEC priority" | sed -e 's/^\[[0-9: -]*\] /  /' -e 's/will retry in [0-9.]*s/will retry/' | sort -u | head -n 12
  stop_mine
  echo "stopped"
done
rm -rf "$W"
restore; trap - EXIT
echo; echo "> openplc-ctl start"; openplc-ctl start
echo "> stat -c '%u:%g %a' keyOPENPLC.pem $RUN"; stat -c '%u:%g %a' "$KEY" "$RUN" 2>/dev/null || ls -ldn "$KEY" "$RUN"
R
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo "# Abilities under test: $OPENPLC_NONROOT_ABILITIES (user $OPENPLC_NONROOT_ID)"
  target_part | qnx_root || rc=$?
  echo
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
