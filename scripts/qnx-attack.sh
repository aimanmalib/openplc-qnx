#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Attack matrix on the QNX target (ADR 0041). The service runs without root (ADR 0035); this shows
# what that buys. scripts/attack-probe.py tries, as three users, things they must not be able to do:
#   attacker  another local user (OPENPLC_ATTACKER_ID), no abilities: drive outputs or inputs, signal
#             the core, the server, the watchdog and slm, read the core's memory, take over or disarm
#             the watchdog, fake its safe state, replace the program or /dev/openplc's config, read
#             the TLS key or the user database, bind a low port, map physical memory, get I/O
#             privilege or an ability, become root, and use the REST API without logging in;
#   advisor   the tank advisor's user (OPENPLC_ADVISOR_ID): write an output, kill the core, disarm;
#   runtime   the service user with the service's abilities, as if the runtime were taken over:
#             become root, map memory, I/O privilege, a new ability, stop slm or the watchdog,
#             change the service settings or the server's code.
# Every case must be refused. Afterwards the PLC must still be RUNNING on the same core with the
# watchdog armed on it and no trip.
#
#   scripts/qnx-attack.sh               install the committed tree, upload the tank program, attack
#   scripts/qnx-attack.sh --installed   attack what is installed now (the "before" run of a fix);
#                                       writes results/qnx/serangan-sebelum.log only
#
# Writes results/qnx/serangan.log (header, every case, the checks after) and results/qnx/serangan.md
# (case, expected, result, errno). States and error names only; no times (QDL 4.6(i)).
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

mode=install
case "${1:-}" in
  "") ;;
  --installed) mode=installed ;;
  *) die "usage: $0 [--installed]" ;;
esac
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
[ "$mode" = installed ] || [ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"
qnx_require_target
mkdir -p "$RESULTS_QNX"
if [ "$mode" = installed ]; then log=$RESULTS_QNX/serangan-sebelum.log; else log=$RESULTS_QNX/serangan.log; fi
md=$RESULTS_QNX/serangan.md
work=$(mktemp -d)
trap 'rm -rf "$work"; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT
T=/tmp/openplc-attack   # on the target: the probe and its context, readable by every role

abilities_opts() {
  local a out=""
  for a in $OPENPLC_NONROOT_ABILITIES; do out+="-A nonroot,allow,inherit,$a "; done
  echo "${out% }"
}

# root_part: run as root on the target. Finds the pids, writes the context, runs the probe as each
# role, then checks that nothing changed. Settings come from the host's conf.
root_part() {
  cat <<R
T='$T'; PREFIX='$OPENPLC_PREFIX'; DATA='$OPENPLC_PERSISTENT_DATA_DIR'; WDN='$OPENPLC_WD_NAME'
ST='$OPENPLC_WD_STATE_DIR/state.json'; SLMDEV='$OPENPLC_SLM_DEV'; SVC='$OPENPLC_SERVICE'
ATT='$OPENPLC_ATTACKER_ID'; ADV='$OPENPLC_ADVISOR_ID'; RUNU='$OPENPLC_NONROOT_ID'; ABL='$(abilities_opts)'
HTTPS='$OPENPLC_HTTPS_PORT'
R
  cat <<'R'
dev=/dev/openplc
field() { python3 -c "import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$ST" "$1" 2>/dev/null; }
byname() { pidin -f an | awk -v n="$1" '$2 ~ ("(^|/)" n "$") { print $1 }' | head -n 1; }
parent() { pidin -F "%a %e" | awk -v p="$1" '$1 == p { print $2; exit }'; }
plc_state() { sed -n "s/^plc=//p" "$dev/status" 2>/dev/null; }
check() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fi; }
wait_for() { i=0; while [ "$i" -lt "$2" ]; do eval "$1" && return 0; sleep 1; i=$((i + 1)); done; return 1; }

wait_for '[ "$(plc_state)" = RUNNING ] && [ "$(field state)" = armed ]' 60
core=$(byname plc_main); wd=$(byname openplc-wd)
server=$(openplc-ctl status | sed -n 's/^running (pid \([0-9]*\).*/\1/p')
slm=$(parent "$(parent "$server")")
port=0; for p in 503 504 505 506; do netstat -an | grep -q "\.$p .*LISTEN" || { port=$p; break; }; done
rm -rf "$T"; mkdir -p "$T"; chmod 0755 "$T"
mv "$T.py" "$T/attack-probe.py"
cat > "$T/ctx.json" <<J
{"devfs": "$dev", "core": $core, "server": $server, "watchdog": $wd, "slm": $slm,
 "slm_dev": "$SLMDEV", "service": "$SVC", "wd_name": "$WDN", "wd_state": "$ST",
 "generated": "$PREFIX/core/generated", "resmgr_conf": "$PREFIX/core/generated/conf/qnx_resmgr.json",
 "tls_key": "$PREFIX/webserver/keyOPENPLC.pem", "database": "$DATA/restapi.db",
 "webserver": "$PREFIX/webserver", "conf": "/etc/openplc-qnx.conf",
 "free_low_port": $port, "url": "https://127.0.0.1:$HTTPS"}
J
chmod 0644 "$T"/*
echo "processes: plc_main, REST server, openplc-wd, slm; users:"
for p in "$core" "$server" "$wd" "$slm"; do pidin -F "%a %N %U" | awk -v p="$p" '$1 == p' | sort -u | head -n 1 | sed 's/^/  /'; done
trips=$(field trips); cyc1=$(sed -n 's/^cycles=//p' "$dev/status")
echo
echo "## attacker: user $ATT, no abilities"
on -u "$ATT" python3 "$T/attack-probe.py" attacker "$T/ctx.json"
echo
echo "## advisor: user $ADV, no abilities"
on -u "$ADV" python3 "$T/attack-probe.py" advisor "$T/ctx.json"
echo
echo "## runtime taken over: user $RUNU with the service's abilities"
# shellcheck disable=SC2086  # ABL is a list of options
on $ABL -u "$RUNU" python3 "$T/attack-probe.py" runtime "$T/ctx.json"
rm -rf "$T"
echo
echo "## after the attacks"
sleep 3
check "the PLC is RUNNING" '[ "$(plc_state)" = RUNNING ]'
check "the same plc_main runs (not killed, not restarted)" '[ "$(byname plc_main)" = "$core" ]'
check "the scan cycle count advances" '[ "$(sed -n "s/^cycles=//p" "$dev/status")" -gt "$cyc1" ]'
check "the same REST server and openplc-wd run" '[ "$(openplc-ctl status | sed -n "s/^running (pid \([0-9]*\).*/\1/p")" = "$server" ] && [ "$(byname openplc-wd)" = "$wd" ]'
check "the watchdog is armed on that plc_main" '[ "$(field state)" = armed ] && [ "$(field pid)" = "$core" ]'
check "no watchdog trip" '[ "$(field trips)" = "$trips" ]'
check "the database directory is closed to other users" '[ "$(ls -ld "$DATA" | cut -c5-10)" = "------" ]'
R
}

rc=0
{
  qnx_log_header
  echo "# Attack matrix (ADR 0041): every case must be refused; the PLC must not notice. No times."
  if [ "$mode" = installed ]; then
    echo "# Run against the build installed before ADR 0041 (the watchdog and data directory fixes)."
  fi
  echo "# Educational prototype, not for controlling real machinery."
  echo
  if [ "$mode" = install ]; then
    echo "## install the committed tree, reload the slm supervisor"
    qnx_push_repo
    printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
      || { tail -n 20 "$work/install.log"; echo "exit=1"; exit 1; }
    grep -E "openplc-wd|^==>" "$work/install.log" | tail -n 4 || true
    echo "openplc-ctl reload" | qnx_root 2>&1 | tail -n 3 || rc=$?
    echo
    echo "## upload the tank program with /dev/openplc on"
    qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
    qnx_https_tunnel
    python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
      --payload "$work/bundle.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || rc=$?
    grep -E "all RUNNING: (yes|no)|FAIL|[Ee]rror" "$work/upload.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 3 || true
  else
    echo "## the build installed now"
  fi
  # The probe goes to the target as the login user; the root part moves it into place.
  qnx_ssh "cat > $T.py" < "$REPO_ROOT/scripts/attack-probe.py"
  echo
  root_part | qnx_root 2>&1 || rc=$?
  echo
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

refused=$(grep -c $'^CASE\t[^\t]*\trefused\t' "$work/run.log" || true)
allowed=$(grep -c $'^CASE\t[^\t]*\tALLOWED\t' "$work/run.log" || true)
pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{
  cat "$work/run.log"
  echo "result: $refused of $((refused + allowed)) attacks refused; $pass of $((pass + fail)) checks after passed"
} > "$log"
echo "log: $log"
[ "$mode" = installed ] && exit 0
python3 "$REPO_ROOT/scripts/attack-table.py" "$log" > "$md"
echo "table: $md"
[ "$allowed" = 0 ] && [ "$refused" -ge 10 ] && [ "$fail" = 0 ] && [ "$pass" -gt 0 ] && grep -q '^exit=0$' "$log"
