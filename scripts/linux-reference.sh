#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Linux reference baseline (PRD 4.3): run the upstream tests at the pinned commit in a throwaway
# Debian container and write results/linux/T1.md and results/linux/T2.md. No QNX software involved.
#
#   scripts/linux-reference.sh            build the image, run T1 + T2, write the two reports
#   scripts/linux-reference.sh --no-build reuse the existing image
#   scripts/linux-reference.sh --patched  run on the pinned commit with patches/ applied, to show the
#                                         port's patches leave the Linux results as they were
#
# The baseline exists to tell an upstream failure from a port failure. It is not a comparison.
#
# Env: UPSTREAM_DIR (upstream checkout, default ./upstream, see scripts/fetch-upstream.sh),
#      REF_IMAGE (default openplc-qnx-rujukan), REF_MIN_FREE_GB (refuse below this, default 20),
#      REF_OUT_DIR (report directory, default results/linux).
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

IMAGE=${REF_IMAGE:-openplc-qnx-rujukan}
MIN_FREE_GB=${REF_MIN_FREE_GB:-20}
OUT_DIR=${REF_OUT_DIR:-$REPO_ROOT/results/linux}
CONTAINER="$IMAGE-run-$$"
BUILD=1
PATCHED=0
for arg in "$@"; do
  case "$arg" in
    --no-build) BUILD=0 ;;
    --patched) PATCHED=1 ;;
    *) die "unknown argument: $arg (use --no-build and/or --patched)" ;;
  esac
done

command -v docker >/dev/null || die "docker not found"
commit=$(upstream_get commit)
tag=$(upstream_get tag)
[ -n "$commit" ] || die "no commit= in $UPSTREAM_FILE"
git -C "$UPSTREAM_DIR" cat-file -e "$commit^{commit}" 2>/dev/null \
  || die "upstream commit $commit not in $UPSTREAM_DIR (run scripts/fetch-upstream.sh)"

free_gb=$(df -P -BG / | awk 'NR==2 {gsub("G","",$4); print $4}')
[ "$free_gb" -ge "$MIN_FREE_GB" ] || die "only ${free_gb} GB free on /, need ${MIN_FREE_GB} GB"

ctx=$(mktemp -d)
raw=$(mktemp -d)
src=$(mktemp -d)
cleanup() { docker rm -fv "$CONTAINER" >/dev/null 2>&1 || true; rm -rf "$ctx" "$raw" "$src"; }
trap cleanup EXIT

# The tree the tests run on: the pinned commit, or a scratch clone of it with patches/ applied.
tree=$commit
archive_dir=$UPSTREAM_DIR
label="Linux reference"
if [ "$PATCHED" = 1 ]; then
  git clone -q --no-checkout "$UPSTREAM_DIR" "$src/upstream"
  git -C "$src/upstream" checkout -q --detach "$commit"
  UPSTREAM_DIR="$src/upstream" GIT_COMMITTER_NAME=linux-reference GIT_COMMITTER_EMAIL=linux-reference@localhost \
    bash "$REPO_ROOT/scripts/apply-patches.sh" >&2
  tree=$(git -C "$src/upstream" rev-parse HEAD)
  archive_dir=$src/upstream
  label="Linux reference, with patches/ applied"
fi

if [ "$BUILD" = 1 ]; then
  cp "$REPO_ROOT"/tests/linux-reference/{Dockerfile,run-baselines.sh,suites.conf} "$ctx/"
  mkdir "$ctx/requirements"
  git -C "$UPSTREAM_DIR" show "$commit:requirements.txt" > "$ctx/requirements/00-runtime.txt"
  git -C "$UPSTREAM_DIR" ls-tree -r --name-only "$commit" -- core/src/drivers/plugins/python \
    | grep '/requirements\.txt$' | while read -r f; do
        plugin=$(basename "$(dirname "$f")")
        git -C "$UPSTREAM_DIR" show "$commit:$f" > "$ctx/requirements/plugin-$plugin.txt"
      done
  echo "building $IMAGE" >&2
  docker build -q -t "$IMAGE" "$ctx" >/dev/null
fi

chmod 0777 "$raw"
echo "running T1 + T2 in $CONTAINER (upstream $tag)" >&2
git -C "$archive_dir" archive "$tree" \
  | docker run -i --name "$CONTAINER" --network none \
      --user "$(id -u):$(id -g)" -e HOME=/work \
      --tmpfs /work:rw,exec,size=2g -v "$raw:/out" "$IMAGE"

repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD)
generated=$(date -u +"%Y-%m-%d %H:%M:%SZ")
platform="Linux reference container ($IMAGE: python:3.12-slim, Debian), not QNX"
note="Baseline only: it shows which upstream tests already pass or fail on Linux at the pinned commit, \
so a failure on the port can be told apart from an existing upstream one. It is not a comparison."
if [ "$PATCHED" = 1 ]; then
  note="$note The tree is the pinned commit with this repository's patches/ applied ($(ls "$REPO_ROOT"/patches/*.patch | wc -l) patches), \
to show they leave the Linux results as they were."
fi
mkdir -p "$OUT_DIR"
common=(--platform "$platform" --note "$note" --env "$raw/env.txt" --upstream "$tag $commit"
        --repo "$repo_sha" --generated "$generated")

python3 "$REPO_ROOT/scripts/testreport.py" t1 --log "$raw/t1.log" \
  --title "T1: upstream host C++ tests (tests/host/run.sh), $label" "${common[@]}" \
  > "$OUT_DIR/T1.md"

junit=()
for xml in "$raw"/t2-*.xml; do
  [ -e "$xml" ] || die "pytest wrote no JUnit file (see container output above)"
  name=$(basename "$xml" .xml); name=${name#t2-}
  junit+=(--junit "$name=$xml")
done
python3 "$REPO_ROOT/scripts/testreport.py" t2 "${junit[@]}" \
  --title "T2: upstream pytest suites, $label" "${common[@]}" \
  > "$OUT_DIR/T2.md"

echo "wrote $OUT_DIR/T1.md and $OUT_DIR/T2.md" >&2
