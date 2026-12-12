#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Record the tank page on the QNX target for the hosted replay (slice L8, ADR 0059).
#
#   scripts/qnx-demo-record.sh      writes docs/demo/data/normal.jsonl and results/qnx/demo-record.log
#
# Installs the committed tree on the target, restarts the runtime and its watchdog, uploads the tank
# program with /dev/openplc on (mode OPENPLC_ADVISOR_DEVFS_MODE, so the advisor may read), then runs
# demo/tank/plant.py and web.py (--io devfs) as root and the advisor as OPENPLC_ADVISOR_ID, rules only.
# Through an SSH tunnel scripts/demo-record.py reads /api/tank SAMPLES times, holding the stop input
# from reading STOP_FROM to STOP_TO. The file keeps values only, numbered, no clock (QDL 4.6(i)). The
# usual 0660 bundle is uploaded at the end. The hog run's readings come from scripts/qnx-cpuhog.sh.
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
WEB_PORT=${OPENPLC_TANK_WEB_PORT:-8080}
SAMPLES=${SAMPLES:-120}; STOP_FROM=${STOP_FROM:-55}; STOP_TO=${STOP_TO:-80}
SETTLE_S=${SETTLE_S:-15}
HOLD_S=$((SETTLE_S + SAMPLES * 3 / 2 + 40))   # plant, page and advisor end by themselves after this
OUT=$REPO_ROOT/docs/demo/data/normal.jsonl
ADVISOR_STATE=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["advisor"]["state_file"])' \
  "$REPO_ROOT/demo/tank/tank.toml")
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"

qnx_require_target
mkdir -p "$RESULTS_QNX" "$(dirname "$OUT")"
log=$RESULTS_QNX/demo-record.log
work=$(mktemp -d)
tank_pid=
trap 'rm -rf "$work"; for p in $tank_pid ${QNX_TUNNEL_PID:-}; do kill "$p" 2>/dev/null; done; true' EXIT

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo "# Tank page readings for the hosted replay (docs/demo/). Values only, numbered, no clock."
  echo
  echo "## install the committed tree; restart the runtime; upload the tank program (/dev/openplc mode $OPENPLC_ADVISOR_DEVFS_MODE)"
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; rc=1; }
  grep -E "^==>" "$work/install.log" | tail -n 4 || true
  qnx_tank_bundle "$OPENPLC_ADVISOR_DEVFS_MODE" "$work/program.zip" || rc=$?
  qnx_tank_bundle "" "$work/usual.zip" || rc=$?
  printf '%s\n' "openplc-ctl reload >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  qnx_tunnel "$OPENPLC_HTTPS_PORT" "$WEB_PORT"
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/program.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || rc=$?
  grep -E "all RUNNING: (yes|no)" "$work/upload.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 1 || true
  if [ "$rc" = 0 ]; then
    echo
    echo "## plant.py, web.py (root) and the advisor ($OPENPLC_ADVISOR_ID, rules only) on the target"
    qnx_tank_advisor_cmd record "$HOLD_S" "$WEB_PORT" "$ADVISOR_STATE" \
      | qnx_root > "$work/tank" 2>&1 &
    tank_pid=$!
    lp=QNX_LOCAL_$WEB_PORT
    up=0
    qnx_page_up "http://127.0.0.1:${!lp}/" && up=1
    if [ "$up" = 1 ]; then
      echo "page answers through the tunnel; $SETTLE_S s of pump cycles first"
      sleep "$SETTLE_S"
      echo
      echo "## $SAMPLES readings, the stop input held from reading $STOP_FROM to $STOP_TO"
      python3 "$REPO_ROOT/scripts/demo-record.py" "http://127.0.0.1:${!lp}" "$work/normal.jsonl" \
        --samples "$SAMPLES" --stop-from "$STOP_FROM" --stop-to "$STOP_TO" || rc=$?
      [ "$rc" = 0 ] && cp "$work/normal.jsonl" "$OUT" && echo "wrote docs/demo/data/normal.jsonl"
    else
      echo "the tank page did not answer"; rc=1
    fi
    wait "$tank_pid" || rc=$?
    tank_pid=
    tail -n 1 "$work/tank"
    printf '%s\n' "echo 0 > /dev/openplc/ix/0.3" | qnx_root 2>&1 || rc=$?
  fi
  echo
  echo "## leave the runtime restarted with the usual 0660 bundle"
  printf '%s\n' "openplc-ctl restart >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/usual.zip" --hold 5 --every 5 > "$work/usual.log" 2>&1 || rc=$?
  grep -E "all RUNNING: (yes|no)" "$work/usual.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 1 || true
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
