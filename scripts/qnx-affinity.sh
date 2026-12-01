#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# CPU affinity on QNX (stretch R3, patches/0008): build port/qnx/tests/affinity_test.c on the
# target with its clang against the installed, patched runtime tree, run it as the login user
# (not root), and write results/qnx/affinity.log with the standard header. Run
# scripts/build-qnx.sh first so the installed tree carries patch 0008.
#
#   scripts/qnx-affinity.sh [log-name]      default affinity
#
# Educational prototype, not for controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-affinity}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"

target_part() {
  echo "SRC='$OPENPLC_PREFIX/core/src/plc_app'; CC='$OPENPLC_CC'; W='$1'; export SRC CC W"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
c 'id -un'
c '$CC --version | head -n 1'
c 'grep -c "_NTO_TCTL_RUNMASK" "$SRC/thread_affinity.h"' &&
c '$CC -Wall -Wextra -Werror -I"$SRC" -o "$W/affinity_test" "$W/affinity_test.c" -lpthread' &&
c '"$W/affinity_test"'
r=$?
rm -rf "$W"
exit $r
R
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo
  echo "## port/qnx/tests/affinity_test.c against thread_affinity.h from patches/0008"
  w=$(qnx_ssh 'mktemp -d' | tr -d '\r') || die "could not make a work directory on the target"
  qnx_ssh "cat > '$w/affinity_test.c'" < "$REPO_ROOT/port/qnx/tests/affinity_test.c" \
    || die "could not copy affinity_test.c to the target"
  target_part "$w" | qnx_ssh 'sh -s' || rc=$?
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
