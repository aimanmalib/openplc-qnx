#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Reachability check for the QNX target (QSTI in QEMU on a separate machine).
#
#   scripts/sasaran.sh hidup   exit 0 when the target answers `uname -s` = QNX within
#                              the time limit, exit 1 otherwise ("hidup" = alive)
#
# Env: OPENPLC_QNX_SSH_CONFIG (ssh config file with the target alias; default
# ~/.local/state/openplc-qnx/ssh_config), OPENPLC_QNX_HOST (alias, default qnx-makmal),
# SASARAN_TIMEOUT (seconds, default 15).
set -uo pipefail

CFG=${OPENPLC_QNX_SSH_CONFIG:-$HOME/.local/state/openplc-qnx/ssh_config}
HOST=${OPENPLC_QNX_HOST:-qnx-makmal}
LIMIT=${SASARAN_TIMEOUT:-15}

hidup() {
  [ -r "$CFG" ] || { echo "target offline: ssh config not found ($CFG)"; return 1; }
  local out
  out=$(timeout "$LIMIT" ssh -F "$CFG" -o BatchMode=yes -o ConnectTimeout="$LIMIT" \
        "$HOST" 'uname -s' 2>/dev/null) || { echo "target offline: no answer from $HOST"; return 1; }
  if [ "$(printf '%s' "$out" | tr -d '\r\n')" = "QNX" ]; then
    echo "target online: $HOST is QNX"
    return 0
  fi
  echo "target offline: $HOST answered '${out%%$'\n'*}', not QNX"
  return 1
}

case "${1:-}" in
  hidup) hidup ;;
  *) echo "usage: $0 hidup" >&2; exit 2 ;;
esac
