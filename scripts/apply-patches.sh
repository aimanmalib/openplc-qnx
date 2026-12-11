#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Apply patches/*.patch (git format-patch series, in name order) to the upstream
# checkout with `git am`. The checkout must sit at the pinned commit with no local
# changes, so every run starts from the same tree.
#
#   scripts/apply-patches.sh           apply on top of the pinned commit
#   scripts/apply-patches.sh --reset   first reset ./upstream to the pinned commit
#
# Env: UPSTREAM_DIR (default ./upstream), PATCH_DIR (default ./patches), UPSTREAM_FILE (pin file;
# its optional extra_patches= folder, next to the pin file, is applied after PATCH_DIR).
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

PATCH_DIR=${PATCH_DIR:-$REPO_ROOT/patches}
commit=$(upstream_get commit)
[ -n "$commit" ] || die "UPSTREAM needs commit="
git -C "$UPSTREAM_DIR" rev-parse --git-dir >/dev/null 2>&1 \
  || die "no upstream checkout at $UPSTREAM_DIR (run scripts/fetch-upstream.sh)"

if [ "${1:-}" = "--reset" ]; then
  git -C "$UPSTREAM_DIR" am --abort >/dev/null 2>&1 || true
  git -C "$UPSTREAM_DIR" checkout -q --detach "$commit"
  git -C "$UPSTREAM_DIR" reset -q --hard "$commit"
elif [ $# -gt 0 ]; then
  die "unknown argument: $1"
fi

head=$(git -C "$UPSTREAM_DIR" rev-parse HEAD)
[ "$head" = "$commit" ] || die "upstream HEAD is $head, expected pinned $commit (use --reset)"
[ -z "$(git -C "$UPSTREAM_DIR" status --porcelain --untracked-files=no)" ] \
  || die "upstream checkout has local changes (use --reset)"

shopt -s nullglob
patches=("$PATCH_DIR"/*.patch)
if [ ${#patches[@]} -eq 0 ]; then
  echo "0 patches applied (none in $PATCH_DIR)"
  exit 0
fi
# A pin file may name a folder of patches only its tag needs (patches/v4.4.0.upstream, ADR 0034).
extra=$(upstream_get extra_patches)
if [ -n "$extra" ]; then
  extra=$(cd "$(dirname "$UPSTREAM_FILE")" && pwd)/$extra
  extra_patches=("$extra"/*.patch)
  [ ${#extra_patches[@]} -gt 0 ] || die "no patches in $extra"
  patches+=("${extra_patches[@]}")
fi

# git am needs a committer identity; patch authorship is kept from each patch.
if ! git -c user.name="${GIT_COMMITTER_NAME:-openplc-qnx}" \
        -c user.email="${GIT_COMMITTER_EMAIL:-openplc-qnx@localhost}" \
        -C "$UPSTREAM_DIR" am -q --keep-cr "${patches[@]}"; then
  git -C "$UPSTREAM_DIR" am --abort >/dev/null 2>&1 || true
  die "a patch did not apply cleanly on $commit"
fi
echo "${#patches[@]} patches applied on $commit"
