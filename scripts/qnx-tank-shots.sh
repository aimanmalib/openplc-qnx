#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Screenshots of the tank page served by the QNX target, for the codelab (slice P17).
#
#   scripts/qnx-tank-shots.sh          writes docs/codelab/en/img/tank-on-qnx.png, docs/img/tank-{1280,390,320-ms}.png
#                                      (README, deck; ADR 0042), docs/img/tank-3d-{1280,390}.png (ADR 0049)
#                                      and results/qnx/tank-shots.log
#   scripts/qnx-tank-shots.sh --gif    writes docs/img/tank-on-qnx.gif and results/qnx/tank-gif.log (README, slice P20)
#
# Copies and installs the committed tree on the target, restarts the runtime and its watchdog, uploads the tank program as
# the Editor built it with /dev/openplc on (Modbus master dropped), then runs demo/tank/plant.py and
# demo/tank/web.py (--io devfs) on the target as root for HOLD_S seconds. The page is reached through
# an SSH tunnel and captured by scripts/tank-shots.py or scripts/tank-gif.py (host Playwright; run this script through the
# host's browser-test queue). The runtime login is used by the upload only, read from ADMIN_FILE.
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

HOLD_S=${HOLD_S:-150}
WEB_PORT=${OPENPLC_TANK_WEB_PORT:-8080}
ADMIN_FILE=${OPENPLC_QNX_ADMIN_FILE:-$HOME/.local/state/openplc-qnx/runtime-admin.json}
MODE=shots
case "${1:-}" in
  '') ;;
  --gif) MODE=gif ;;
  *) die "usage: $0 [--gif]" ;;
esac
IMG_DIR=$REPO_ROOT/docs/codelab/en/img
[ "$MODE" = gif ] && IMG_DIR=$REPO_ROOT/docs/img
case "$HOLD_S" in ''|*[!0-9]*|0) die "HOLD_S is whole seconds above 0" ;; esac
[ -f "$ADMIN_FILE" ] || die "no runtime admin file at $ADMIN_FILE; run scripts/qnx-t4.sh or qnx-check.sh first"

qnx_require_target
mkdir -p "$RESULTS_QNX" "$IMG_DIR"
log="$RESULTS_QNX/tank-$MODE.log"
work=$(mktemp -d)
tank_pid=
trap 'rm -rf "$work"; [ -n "$tank_pid" ] && kill "$tank_pid" 2>/dev/null; [ -n "${QNX_TUNNEL_PID:-}" ] && kill "$QNX_TUNNEL_PID" 2>/dev/null; true' EXIT

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  if [ "$MODE" = gif ]; then echo "# Tank page served by the QNX target, recorded as a GIF for the README."
  else echo "# Tank page served by the QNX target, captured for the codelab."; fi
  echo
  echo "## install the committed tree, reload the supervisor, upload the tank program with /dev/openplc on"
  qnx_push_repo
  # The copy replaces the port directory and with it the built openplc-wd, so install builds it again;
  # reload then has the supervisor start the server and the watchdog (the page shows it armed, ADR 0042).
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; rc=1; }
  grep -E "openplc-wd|^==>" "$work/install.log" | tail -n 4 || true
  printf '%s\n' "openplc-ctl reload >/dev/null && sleep 5 && openplc-ctl status" | qnx_root 2>&1 || rc=$?
  qnx_tunnel "$OPENPLC_HTTPS_PORT" "$WEB_PORT"
  # The Editor's tank build with /dev/openplc on and the Modbus master dropped (lib-qnx.sh): the page
  # and the plant use the QNX files, and the plugin beats the watchdog once per scan (ADR 0040, 0042).
  qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$ADMIN_FILE" \
    --payload "$work/bundle.zip" --hold 5 --every 5 || rc=$?
  if [ "$rc" = 0 ]; then
    echo
    echo "## plant.py and web.py --io devfs on the target for $HOLD_S s"
    printf '%s\n' "cd '$OPENPLC_PORT_DIR/demo/tank' &&
          { python3 plant.py --io devfs > /tmp/shots-plant.log 2>&1 & p1=\$!;
            python3 web.py --io devfs --port '$WEB_PORT' > /tmp/shots-web.log 2>&1 & p2=\$!;
            sleep '$HOLD_S'; kill \$p1 \$p2; wait; echo 'plant.py and web.py stopped'; }" | qnx_root \
      > "$work/tank" 2>&1 &
    tank_pid=$!
    lp=QNX_LOCAL_$WEB_PORT
    up=0
    for _ in $(seq 1 30); do
      if curl -fsS -o /dev/null "http://127.0.0.1:${!lp}/"; then up=1; break; fi
      sleep 1
    done
    if [ "$up" = 1 ]; then
      echo "page answers through the tunnel"
      sleep 20   # a few pump cycles, so the page shows a moving level and a PLC state
      curl -fsS "http://127.0.0.1:${!lp}/api/tank" | python3 -c 'import json, sys
d = json.load(sys.stdin); w = d.get("watchdog") or {}
print("page state: runtime", d.get("runtime"), "| watchdog", w.get("state", "none"), "| safe", w.get("safe"))' || rc=$?
      if [ "$MODE" = gif ]; then
        python3 "$REPO_ROOT/scripts/tank-gif.py" "http://127.0.0.1:${!lp}" "$IMG_DIR/tank-on-qnx.gif" || rc=$?
        echo "wrote docs/img/tank-on-qnx.gif"
      else
        python3 "$REPO_ROOT/scripts/tank-shots.py" "http://127.0.0.1:${!lp}" "$work/shots" || rc=$?
        cp "$work/shots/tank-1280.png" "$IMG_DIR/tank-on-qnx.png"
        for f in tank-1280.png tank-390.png tank-320-ms.png tank-3d-1280.png tank-3d-390.png; do
          cp "$work/shots/$f" "$REPO_ROOT/docs/img/$f"
        done
        echo "wrote docs/codelab/en/img/tank-on-qnx.png and docs/img/tank-{1280,390,320-ms,3d-1280,3d-390}.png"
      fi
    else
      echo "the tank page did not answer"; rc=1
    fi
    wait "$tank_pid" || rc=$?
    tank_pid=
    cat "$work/tank"
  fi
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
