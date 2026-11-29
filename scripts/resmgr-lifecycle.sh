#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build plugins/qnx_resmgr against the pinned upstream checkout and run its lifecycle harness
# (25 dlopen/init/start/stop/cleanup/dlclose pairs + shadow image rules) on this host.
# Writes results/linux/resmgr-lifecycle.log with the standard header. The same harness runs on
# the QNX target later; this log is the Linux run only.
#
#   scripts/resmgr-lifecycle.sh          needs scripts/fetch-upstream.sh first, cc and make
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

[ -r "$UPSTREAM_DIR/core/src/drivers/plugin_types.h" ] || die "upstream checkout missing; run scripts/fetch-upstream.sh"
command -v cc >/dev/null && command -v make >/dev/null || die "needs cc and make"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -r "$REPO_ROOT/plugins/qnx_resmgr" "$work/"
make -C "$work/qnx_resmgr" clean >/dev/null

out=${RESULTS_LINUX:-$REPO_ROOT/results/linux}/resmgr-lifecycle.log
mkdir -p "$(dirname "$out")"
repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD)
git -C "$REPO_ROOT" diff --quiet HEAD -- plugins/qnx_resmgr || repo_sha="$repo_sha (plugin modified)"
{
  echo "# uname -a: $(uname -srvmo)"
  echo "# upstream: $(upstream_get tag) $(upstream_get commit)"
  echo "# repo: $repo_sha"
  echo "# utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "# cc: $(cc --version | head -n 1)"
  echo
  # Paths are shown relative to the repository; the upstream logger's own compiler warnings are dropped
  # (the plugin's files build with -Werror, so any warning there fails the build instead).
  make -s -C "$work/qnx_resmgr" OPENPLC_SRC="$UPSTREAM_DIR" test 2>&1 \
    | sed -e "s|$REPO_ROOT/||g" -e "s|$work/||g" | grep -E '^(PASS|FAIL|OK|FAILED|dlopen)' || true
} > "$out"
grep -q '^OK: 0 failure(s)$' "$out" || { tail -n 20 "$out" >&2; die "lifecycle harness failed; see $out"; }
echo "lifecycle harness passed: $out"
