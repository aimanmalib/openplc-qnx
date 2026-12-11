#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Heartbeat watchdog on the QNX target (ADR 0040): openplc-wd gets one pulse per scan cycle from the
# qnx_resmgr plugin; a core that stops beating (kill -STOP here) must be met with safe outputs, a
# SIGKILL, a new plc_main from the REST server's runtime manager and RUNNING again. Also: a PLC
# stopped on purpose is not a fault, and slm restarts the watchdog itself.
#
#   scripts/qnx-watchdog.sh
#
# Installs the committed tree on the target (install-qnx.sh, then openplc-ctl reload so slm reads
# the new configuration), uploads the tank program with /dev/openplc on (no Modbus master), runs the
# checks and writes results/qnx/watchdog.log: the standard header, then one PASS or FAIL line per
# check and a count. States only; no times are measured or printed (QDL 4.6(i)).
# The lab admin comes from OPENPLC_QNX_ADMIN_FILE, as in scripts/qnx-t3.sh. See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"
qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/watchdog.log
work=$(mktemp -d)
trap 'rm -rf "$work"; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

# Helpers for the root shell on the target (ksh). check NAME COMMAND prints PASS or FAIL;
# wait_for COMMAND N tries once a second, N times. Nothing here prints a time.
HELPERS='
st='"$OPENPLC_WD_STATE_DIR"'/state.json
dev=/dev/openplc
port='"$OPENPLC_PORT_DIR"'
field() { python3 -c "import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$st" "$1" 2>/dev/null; }
core() { pidin -f an | awk '"'"'$2 ~ /plc_main$/ { print $1 }'"'"'; }
wdpid() { pidin -f an | awk '"'"'$2 ~ /openplc-wd$/ { print $1 }'"'"'; }
plc_state() { sed -n "s/^plc=//p" "$dev/status" 2>/dev/null; }
check() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fi; }
wait_for() { i=0; while [ "$i" -lt "$2" ]; do eval "$1" && return 0; sleep 1; i=$((i + 1)); done; return 1; }
'

rest() { # rest stop|start: the REST server stops or starts the PLC (as an operator would)
  python3 - "$QNX_HTTPS_URL" "$ADMIN_FILE" "$1" <<'PY'
import sys
import os
sys.path.insert(0, os.path.join(os.environ["REPO_ROOT"], "scripts"))
import rtclient
rt = rtclient.Runtime(sys.argv[1])
rt.admin(sys.argv[2])
word = {"stop": "STOPPED", "start": "RUNNING"}[sys.argv[3]]
rt.call("GET", f"{sys.argv[3]}-plc")
got = rt.wait_status(word, 60)
print(f"REST {sys.argv[3]}-plc: status {got}")
sys.exit(0 if got else 1)
PY
}
export REPO_ROOT

rc=0
{
  qnx_log_header
  echo "# Heartbeat watchdog openplc-wd on the QNX target (ADR 0040). States only, no times."
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## install the committed tree, reload the slm supervisor"
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; echo "exit=1"; exit 1; }
  grep -E "openplc-wd|supervisor configuration|^==>" "$work/install.log" | tail -n 8 || true
  echo "openplc-ctl reload" | qnx_root 2>&1 | tail -n 3 || rc=$?

  echo
  echo "## upload the tank program with /dev/openplc on (watchdog key: $OPENPLC_WD_NAME)"
  qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/bundle.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || rc=$?
  # Only the verdict: the helper's own lines carry elapsed seconds, and this log has no times.
  grep -E "all RUNNING: (yes|no)|FAIL|[Ee]rror" "$work/upload.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 3 || true

  echo
  echo "## a core that stops beating: kill -STOP plc_main"
  { echo "$HELPERS"; cat <<'SH'; } | qnx_root 2>&1 || rc=$?
check "slm runs openplc-wd" '[ -n "$(wdpid)" ]'
wait_for '[ "$(plc_state)" = RUNNING ]' 30
c1=$(core)
check "watchdog armed on the running plc_main" 'wait_for "[ \"\$(field state)\" = armed ] && [ \"\$(field pid)\" = \"$c1\" ]" 20'
echo 150 > "$dev/iw/0"; echo 0 > "$dev/ix/0.3"
check "pump on before the fault (level below LOW_LEVEL)" 'wait_for "[ \"\$(cat $dev/qx/0.0)\" = 1 ]" 10'
t1=$(field trips)
kill -STOP "$c1"
check "trip: state file says tripped, outputs safe" 'wait_for "[ \"\$(field state)\" = tripped ] && [ \"\$(field safe)\" = True ]" 30'
check "trip reason is a missing heartbeat" '[ "$(field reason)" = no-beat ] && [ "$(field trips)" = $((t1 + 1)) ]'
check "plant sees the pump off (tank.toml safe_outputs, device not read)" \
  '[ "$(cd "$port/demo/tank" && python3 -c "import tankio; print(tankio.read_outputs(None, tankio.load_settings())[\"pump\"])")" = False ]'
check "the stopped plc_main is gone (SIGKILL from the watchdog)" 'wait_for "! kill -0 $c1 2>/dev/null" 30'
check "the runtime manager started a new plc_main" 'wait_for "[ -n \"\$(core)\" ] && [ \"\$(core)\" != \"$c1\" ]" 90'
check "RUNNING again" 'wait_for "[ \"\$(plc_state)\" = RUNNING ]" 90'
c2=$(core)
check "watchdog armed on the new core, outputs released" 'wait_for "[ \"\$(field state)\" = armed ] && [ \"\$(field pid)\" = \"$c2\" ] && [ \"\$(field safe)\" = False ]" 30'
echo 150 > "$dev/iw/0"; echo 0 > "$dev/ix/0.3"
check "pump follows the PLC again" 'wait_for "[ \"\$(cat $dev/qx/0.0)\" = 1 ]" 10'
SH

  echo
  echo "## a PLC stopped on purpose is not a fault"
  rest stop || rc=$?
  { echo "$HELPERS"; cat <<'SH'; } | qnx_root 2>&1 || rc=$?
t2=$(field trips)
check "watchdog idle after the operator's stop (DISARM)" 'wait_for "[ \"\$(field state)\" = idle ]" 15'
sleep 5
check "no trip while the PLC is stopped" '[ "$(field state)" = idle ] && [ "$(field trips)" = "$t2" ] && [ -n "$(core)" ]'
SH
  rest start || rc=$?
  { echo "$HELPERS"; cat <<'SH'; } | qnx_root 2>&1 || rc=$?
check "armed again after the operator's start" 'wait_for "[ \"\$(field state)\" = armed ] && [ \"\$(field pid)\" = \"\$(core)\" ]" 30'
SH

  echo
  echo "## slm restarts the watchdog itself; the plugin registers again"
  { echo "$HELPERS"; cat <<'SH'; } | qnx_root 2>&1 || rc=$?
w1=$(wdpid)
kill -9 "$w1"
check "slm started a new openplc-wd" 'wait_for "[ -n \"\$(wdpid)\" ] && [ \"\$(wdpid)\" != \"$w1\" ]" 30'
check "the running core registered with it and is armed" 'wait_for "[ \"\$(field state)\" = armed ] && [ \"\$(field pid)\" = \"\$(core)\" ]" 30'
check "the PLC stayed RUNNING" '[ "$(plc_state)" = RUNNING ]'
SH
  echo
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{ cat "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
echo "log: $log ($pass of $((pass + fail)) passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ] && grep -q '^exit=0$' "$log"
