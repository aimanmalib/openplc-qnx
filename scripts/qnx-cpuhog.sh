#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# A CPU hog above the web server on the QNX target (ADR 0045): one busy process per CPU at a
# priority above the REST server; the tank must keep regulating through /dev/openplc and the
# heartbeat watchdog must not trip, while the web server gets no CPU at all.
#
#   scripts/qnx-cpuhog.sh
#
# Installs the committed tree on the target (install-qnx.sh, then openplc-ctl reload), uploads the
# tank program with /dev/openplc on (no Modbus master), runs demo/tank/tests/cpu-hog.sh as root
# and writes results/qnx/beban-cpu.log: the standard header, one PASS or FAIL line per check and a
# count. States only; no times are measured or printed (QDL 4.6(i)).
# The lab admin comes from OPENPLC_QNX_ADMIN_FILE, as in scripts/qnx-t3.sh. See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -eq 0 ] || die "usage: $0 (no arguments)"
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-check.sh first"
qnx_require_target
mkdir -p "$RESULTS_QNX"
log=$RESULTS_QNX/beban-cpu.log
work=$(mktemp -d)
trap 'rm -rf "$work"; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

rc=0
{
  qnx_log_header
  echo "# A CPU hog above the web server; the PLC keeps the tank in its band (ADR 0045). States only, no times."
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## install the committed tree, reload the slm supervisor"
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; echo "exit=1"; exit 1; }
  grep -E "^==>" "$work/install.log" | tail -n 4 || true
  echo "openplc-ctl reload" | qnx_root 2>&1 | tail -n 3 || rc=$?

  echo
  echo "## upload the tank program with /dev/openplc on"
  qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/bundle.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || rc=$?
  # Only the verdict: the helper's own lines carry elapsed seconds, and this log has no times.
  grep -E "all RUNNING: (yes|no)|FAIL|[Ee]rror" "$work/upload.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 3 || true

  echo
  printf "TANK_DIR='%s/demo/tank' sh '%s/demo/tank/tests/cpu-hog.sh'\n" "$OPENPLC_PORT_DIR" "$OPENPLC_PORT_DIR" \
    | qnx_root 2>&1 || rc=$?
  echo
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$work/run.log"

pass=$(grep -c '^PASS ' "$work/run.log" || true)
fail=$(grep -c '^FAIL ' "$work/run.log" || true)
# tar on the target warns about file times a moment ahead of its clock; those lines carry no result.
{ grep -v -E '^tar: .*time stamp .* in the future$' "$work/run.log"; echo "result: $pass of $((pass + fail)) checks passed"; } > "$log"
echo "log: $log ($pass of $((pass + fail)) passed)"
[ "$fail" = 0 ] && [ "$pass" -gt 0 ] && grep -q '^exit=0$' "$log"
