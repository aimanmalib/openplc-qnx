#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the safe-state resource manager codelab (codelab/en/resmgr-safe-state.md) on the QNX target
# the way a reader does, and check every step's output: results/qnx/codelab-safe.log.
#
#   scripts/qnx-codelab-safe.sh [log-name]      default codelab-safe
#
# The commands are not typed here: scripts/codelab-arahan.py --emit extracts the page's target
# blocks (ADR 0008) and they run as root through "sudo -i", in page order. The copy block is
# replaced by safeout.c from the committed tree (HEAD), so the log reports on committed code.
# scripts/codelab-expect.py then checks each step against codelab/en/resmgr-safe-state.expect.json.
# The log has no timings (QNX licence): PASS or FAIL per step. Educational prototype, not for
# controlling real machinery.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-codelab-safe}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
PAGE=codelab/en/resmgr-safe-state.md
EXPECT=codelab/en/resmgr-safe-state.expect.json
SRC=codelab/src/safe-state/safeout.c
DIR=/data/var/tmp/codelab-safe

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
out=$(mktemp)
trap 'rm -f "$out"' EXIT

cleanup_target() { printf 'slay -f safeout >/dev/null 2>&1 || true\nrm -rf /tmp/safe-state\n' | qnx_root >/dev/null 2>&1 || true; }

run_page() {
  (cd "$REPO_ROOT" && python3 scripts/codelab-arahan.py "$PAGE" --check)
  qnx_ssh "rm -rf '$DIR' && mkdir -p '$DIR'"
  git -C "$REPO_ROOT" show "HEAD:$SRC" | qnx_ssh "cat > '$DIR/safeout.c'"
  {
    printf 't5_replace_get_code() {\n  mkdir -p /tmp/safe-state\n  cp %s/safeout.c /tmp/safe-state/\n}\n' "$DIR"
    (cd "$REPO_ROOT" && python3 scripts/codelab-arahan.py "$PAGE" --emit)
  } | qnx_ssh "cat > '$DIR/codelab.sh'"
  # "sudo -i" prints the image's welcome text first; the log starts at the first "== step" line.
  # stderr joins stdout on the target, so error lines stay in page order in the log.
  qnx_ssh "sudo -n -i sh -c 'sh $DIR/codelab.sh 2>&1' </dev/null" 2>&1 \
    | awk '/^== step/ { on = 1 } on { print }'
  return "${PIPESTATUS[0]}"
}

rc=0
{
  qnx_log_header
  echo "# Educational prototype, not for controlling real machinery."
  echo "# page: $PAGE"
  echo
  cleanup_target
  run_page > "$out" 2>&1 || rc=$?
  cat "$out"
  cleanup_target
  qnx_ssh "rm -rf '$DIR'" || true
  echo
  echo "## each step against $EXPECT"
  [ "$rc" -eq 0 ] || echo "FAIL the page's commands stopped (exit $rc); the last == line names the block"
  python3 "$REPO_ROOT/scripts/codelab-expect.py" "$REPO_ROOT/$EXPECT" "$out" || rc=1
  echo "exit=$rc"
} 2>&1 | tr -d '\r' | tee "$log"
echo "log: $log"
grep -q '^exit=0$' "$log"
