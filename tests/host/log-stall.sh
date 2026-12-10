#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Builds tests/host/log-stall.c against the patched upstream logger and runs it (ADR 0032).
# Host only: plain cc, no target software.
#
#   UPSTREAM_DIR=<patched upstream checkout> tests/host/log-stall.sh
#
# Exit 0 = every log call returned and the logger reconnected; 1 = the test failed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=${UPSTREAM_DIR:?set UPSTREAM_DIR to the patched upstream checkout}/core/src/plc_app/utils
[ -f "$src/log.c" ] || { echo "no $src/log.c" >&2; exit 2; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
${CC:-cc} -std=gnu11 -O1 -D__QNX__ -I"$src" -o "$work/log-stall" "$here/log-stall.c" "$src/log.c" -lpthread
"$work/log-stall" "$work/log.sock"
