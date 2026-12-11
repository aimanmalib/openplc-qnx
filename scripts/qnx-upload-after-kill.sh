#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Regression for the upload stall after kill -9 of the REST server (ADR 0015 item 4, fixed by patch
# 0009, ADR 0032). Before the fix, the first upload or STOP/START after the kill stayed TRANSITIONING
# until openplc-ctl restart.
#
#   scripts/qnx-upload-after-kill.sh
#
# Installs the committed tree on the target, restarts the runtime, uploads the tank program, and checks
# that a REST stop and start reach STOPPED and RUNNING. Then it kills the REST server with -9 and checks
# that slm restarts it on the same PLC core. On that core: an upload of the tank program reaches RUNNING,
# and a REST stop and start reach STOPPED and RUNNING. Last, the scan watchdog's trip count is the same
# as at the start: a stop on purpose is not a fault (ADR 0046: qnx_resmgr stops first and disarms it). Writes
# results/qnx/upload-selepas-kill.log: the standard header, one PASS or FAIL line per check and a count.
# States only; no times are measured or printed (QDL 4.6(i)). The lab admin comes from
# OPENPLC_QNX_ADMIN_FILE, as in scripts/qnx-t3.sh. See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"
qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/upload-selepas-kill.log
work=$(mktemp -d)
trap 'rm -rf "$work"; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

upload() { # upload NAME: the tank program through the REST API; PASS when every status read is RUNNING
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/bundle.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || true
  # Only the verdict: the helper's own lines carry elapsed seconds, and this log has no times.
  if grep -q "all RUNNING: yes" "$work/upload.log"; then echo "PASS $1: the upload compiled and the PLC reads RUNNING"
  else echo "FAIL $1: $(grep -E "all RUNNING|FAIL|[Ee]rror|TRANSITIONING" "$work/upload.log" | tail -n 1 | sed 's/^\[[^]]*\] //')"; fi
}

rest() { # rest stop|start WHERE: the REST server stops or starts the PLC (as an operator would)
  python3 - "$QNX_HTTPS_URL" "$ADMIN_FILE" "$1" "$2" <<'PY'
import os
import sys
sys.path.insert(0, os.path.join(os.environ["REPO_ROOT"], "scripts"))
import rtclient
rt = rtclient.Runtime(sys.argv[1])
rt.admin(sys.argv[2])
word = {"stop": "STOPPED", "start": "RUNNING"}[sys.argv[3]]
rt.call("GET", f"{sys.argv[3]}-plc")
got = rt.wait_status(word, 60)
print(("PASS" if got else "FAIL") + f" REST {sys.argv[3]}-plc {sys.argv[4]}: status {got or 'not ' + word}")
PY
}
export REPO_ROOT

trips() { # the scan watchdog's trip count (state.json), or "none" without a watchdog
  # shellcheck disable=SC2016  # expands in the root shell on the target
  echo "f='$OPENPLC_WD_STATE_DIR/state.json'"'
[ -r "$f" ] && sed -n "s/.*\"trips\": *\([0-9]*\).*/\1/p" "$f" | grep . || echo none' \
    | qnx_root 2>/dev/null | tr -d '\r' | tail -n 1
}

{
  qnx_log_header
  echo "# Upload after kill -9 of the REST server (ADR 0015 item 4, ADR 0032). States only, no times."
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## install the committed tree, restart the runtime"
  # tar on the target warns about file times a moment ahead of its clock; keep those lines out of the log
  if ! (qnx_push_repo) 2> "$work/push.err"; then cat "$work/push.err"; exit 1; fi
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; echo "exit=1"; exit 1; }
  grep -E "^==>" "$work/install.log" | tail -n 2 || true
  echo "openplc-ctl reload && openplc-ctl restart" | qnx_root 2>&1 | tail -n 2 || true
  qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
  qnx_https_tunnel
  upload "before the kill"
  trips0=$(trips)
  rest stop "on the first core" || true
  rest start "on the first core" || true

  echo
  echo "## kill -9 of the REST server"
  # shellcheck disable=SC2016  # expands in the root shell on the target
  echo 'pf='"'$OPENPLC_STATE_DIR/webserver.pid'"'
core() { pidin -f an | while read -r p n; do case "$n" in *plc_main) printf "%s " "$p" ;; esac; done; }
old=$(cat "$pf"); core1=$(core); kill -9 "$old"
i=0; new=
while [ "$i" -lt 60 ]; do
  new=$(cat "$pf" 2>/dev/null)
  [ -n "$new" ] && [ "$new" != "$old" ] && openplc-ctl status > /dev/null 2>&1 && break
  sleep 1; i=$((i + 1))
done
core2=$(core)
if [ -n "$new" ] && [ "$new" != "$old" ]; then echo "PASS slm restarted the REST server (pid $old -> $new)"; else echo "FAIL the REST server did not come back"; fi
if [ -n "$core1" ] && [ "$core1" = "$core2" ]; then echo "PASS the new server reattached to the same plc_main ($core2)"; else echo "FAIL plc_main before $core1, after $core2"; fi' \
    | qnx_root 2>&1 || true

  echo
  echo "## on the reattached core: upload, then stop and start through the REST API"
  sleep 5
  upload "upload after the kill"
  rest stop "on the reattached core" || true
  rest start "on the reattached core" || true
  trips1=$(trips)
  if [ "$trips1" = "$trips0" ]; then echo "PASS the scan watchdog did not trip on the stops (trip count $trips1)"
  else echo "FAIL the scan watchdog tripped: trip count $trips0 -> $trips1"; fi
  echo
  echo "exit=0"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
{ cat "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
echo "log: $log ($pass of $((pass + fail)) passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ]
