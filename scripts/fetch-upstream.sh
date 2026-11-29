#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Clone OpenPLC Runtime at the tag pinned in UPSTREAM into ./upstream (ignored by git)
# and check that the tag still points at the pinned commit.
#
#   scripts/fetch-upstream.sh                 clone or refresh ./upstream
#   scripts/fetch-upstream.sh --update-mirror create or refresh the bare mirror only
#
# Env: UPSTREAM_DIR (checkout, default ./upstream), UPSTREAM_MIRROR (optional local
# bare mirror; used as the clone source when it exists), UPSTREAM_FILE (pin file).
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

tag=$(upstream_get tag)
url=$(upstream_get url)
commit=$(upstream_get commit)
[ -n "$tag" ] && [ -n "$url" ] && [ -n "$commit" ] || die "UPSTREAM needs tag=, url= and commit="

update_mirror() {
  [ -n "${UPSTREAM_MIRROR:-}" ] || die "--update-mirror needs UPSTREAM_MIRROR"
  if [ -d "$UPSTREAM_MIRROR" ]; then
    git -C "$UPSTREAM_MIRROR" fetch -q --prune --tags origin
  else
    git clone -q --mirror "$url" "$UPSTREAM_MIRROR"
  fi
  echo "mirror ready: $UPSTREAM_MIRROR"
}

if [ "${1:-}" = "--update-mirror" ]; then
  update_mirror
  exit 0
fi
[ $# -eq 0 ] || die "unknown argument: $1"

src=$url
if [ -n "${UPSTREAM_MIRROR:-}" ] && [ -d "$UPSTREAM_MIRROR" ]; then
  src=$UPSTREAM_MIRROR
fi

if [ ! -d "$UPSTREAM_DIR/.git" ]; then
  git clone -q --no-checkout "$src" "$UPSTREAM_DIR"
fi
git -C "$UPSTREAM_DIR" fetch -q "$src" "refs/tags/$tag:refs/tags/$tag"
got=$(git -C "$UPSTREAM_DIR" rev-parse "refs/tags/$tag^{commit}")
[ "$got" = "$commit" ] || die "tag $tag points at $got, UPSTREAM pins $commit (tag moved upstream?)"
git -C "$UPSTREAM_DIR" checkout -q --detach "$commit"
echo "upstream ready: $UPSTREAM_DIR at $tag ($commit)"
