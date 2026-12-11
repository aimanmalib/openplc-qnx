#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# The same patch series on the next upstream release (ADR 0034). The project stays pinned to
# UPSTREAM; this builds the runtime from another pin file into its own prefix and data directory on
# the target, runs T3 against it, then makes the pinned install the active one again. The pinned
# build tree and its data are not touched; the next install uses OPENPLC_PREFIX-<tag> and
# OPENPLC_PERSISTENT_DATA_DIR-<tag>, and its own lab admin file.
#
#   scripts/qnx-upstream-next.sh [pin-file]     default patches/v4.4.0.upstream (committed)
#
# Writes results/qnx/build-<tag>.log, results/qnx/T3-<tag>.{log,md,json} and
# results/qnx/build-<tag>-restore.log. Exit 0 only when the build, T3 and the restore pass.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

[ $# -le 1 ] || die "usage: $0 [pin-file]"
pin=$(cd "$(dirname "${1:-$REPO_ROOT/patches/v4.4.0.upstream}")" && pwd)/$(basename "${1:-v4.4.0.upstream}")
rel=${pin#"$REPO_ROOT"/}
[ "$rel" != "$pin" ] || die "the pin file must be inside the repository: $pin"
git -C "$REPO_ROOT" ls-files --error-unmatch -- "$rel" >/dev/null 2>&1 \
  || die "commit $rel first: the target gets the committed tree (git archive HEAD)"
tag=$(UPSTREAM_FILE=$pin upstream_get tag)
case "$tag" in ""|*[!A-Za-z0-9._-]*) die "tag in $rel is empty or has characters other than letters, digits, '.', '_', '-'" ;; esac
[ "$tag" != "$(upstream_get tag)" ] || die "$rel pins $tag, the tag UPSTREAM already pins"

next_conf=/etc/openplc-qnx-$tag.conf
next_prefix=$OPENPLC_PREFIX-$tag
ADMIN_NEXT=${OPENPLC_QNX_ADMIN_FILE_NEXT:-$HOME/.local/state/openplc-qnx/runtime-admin-$tag.json}

qnx_require_target
mkdir -p "$RESULTS_QNX"
qnx_push_repo
was_running=0
echo "openplc-ctl status" | qnx_root > /dev/null 2>&1 && was_running=1

# run_installer LOG CONF PIN: stop the runtime, run port/qnx/install-qnx.sh with these settings and
# pin (paths on the target) and keep the output in LOG with the standard header.
run_installer() {
  local log=$1 conf=$2 pin_t=$3 header_pin=$4 rc
  {
    UPSTREAM_FILE=$header_pin qnx_log_header
    echo
    printf "openplc-ctl stop >/dev/null 2>&1 || true\nOPENPLC_QNX_CONF='%s' OPENPLC_UPSTREAM_FILE='%s' sh '%s/port/qnx/install-qnx.sh' </dev/null\n" \
      "$conf" "$pin_t" "$OPENPLC_PORT_DIR" | qnx_root 2>&1
  } | tr -d '\r' | tee "$log"
  rc=${PIPESTATUS[0]}
  echo "exit=$rc" >> "$log"
  return "$rc"
}

rc=0
# The settings for the next install: the port's own file, then a prefix, venv and data directory of its own.
printf '%s\n' "# Written by scripts/qnx-upstream-next.sh for upstream $tag (ADR 0034)." \
  ". '$OPENPLC_PORT_DIR/port/qnx/openplc-qnx.conf'" \
  "OPENPLC_PREFIX='$next_prefix'" \
  "OPENPLC_VENV='${OPENPLC_VENV/#"$OPENPLC_PREFIX"/$next_prefix}'" \
  "OPENPLC_PERSISTENT_DATA_DIR='$OPENPLC_PERSISTENT_DATA_DIR-$tag'" \
  | qnx_ssh "sudo -n sh -c 'cat > \"\$1\"' sh '$next_conf'" || die "could not write $next_conf on $QNX_HOST"

if run_installer "$RESULTS_QNX/build-$tag.log" "$next_conf" "$OPENPLC_PORT_DIR/$rel" "$pin"; then
  UPSTREAM_FILE=$pin T3_SUFFIX=-$tag OPENPLC_QNX_ADMIN_FILE=$ADMIN_NEXT bash "$REPO_ROOT/scripts/qnx-t3.sh" || rc=1
else
  echo "the $tag build failed; see $RESULTS_QNX/build-$tag.log" >&2
  rc=1
fi

# Back to the pinned install: a fresh copy of the repository (so the plugin is rebuilt against the
# pinned tree), then the default settings and pin.
qnx_push_repo
run_installer "$RESULTS_QNX/build-$tag-restore.log" "$OPENPLC_PORT_DIR/port/qnx/openplc-qnx.conf" \
  "$OPENPLC_PORT_DIR/UPSTREAM" "$UPSTREAM_FILE" || rc=1
if [ "$was_running" = 1 ]; then
  echo "openplc-ctl start" | qnx_root || rc=1
fi
echo "upstream $tag: exit=$rc (logs: build-$tag.log, T3-$tag.md, build-$tag-restore.log)"
exit "$rc"
