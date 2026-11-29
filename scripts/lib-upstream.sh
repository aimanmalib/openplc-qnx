# SPDX-License-Identifier: GPL-3.0-only
# shellcheck shell=bash
# Shared helpers for scripts that read the UPSTREAM pin file. Sourced, not executed.

# Git variables leak in from hooks (pre-commit, pre-push) and would point every
# git call below at the wrong repository.
unset GIT_DIR GIT_INDEX_FILE GIT_WORK_TREE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
UPSTREAM_FILE=${UPSTREAM_FILE:-$REPO_ROOT/UPSTREAM}
UPSTREAM_DIR=${UPSTREAM_DIR:-$REPO_ROOT/upstream}

die() { echo "$(basename "$0"): $*" >&2; exit 1; }

# upstream_get KEY -> value of KEY=... from the pin file (empty when missing)
upstream_get() {
  [ -r "$UPSTREAM_FILE" ] || die "pin file not found: $UPSTREAM_FILE"
  sed -n "s/^$1=//p" "$UPSTREAM_FILE" | head -n 1
}
