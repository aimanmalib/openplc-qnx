#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run a program payload on the upstream runtime (pinned tag) in a throwaway Linux container and record
# whether it reaches RUNNING. Linux reference only: no QNX software is involved.
#
#   scripts/linux-run-payload.sh            build the runtime image if missing, run, write the log
#   scripts/linux-run-payload.sh --build    rebuild the runtime image first
#
# The image is built from the upstream Dockerfile at the pinned commit (install.sh --native).
# Env: UPSTREAM_DIR (default ./upstream), RUNTIME_IMAGE (default openplc-qnx-runtime:<tag>),
#      PAYLOAD_DIR (default demo/tank/payload: program.zip + MANIFEST.txt), HOLD_S (default 60),
#      RUN_LOG (default results/linux/tank-running.log), REF_MIN_FREE_GB (default 20).
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

command -v docker >/dev/null || die "docker not found"
commit=$(upstream_get commit)
tag=$(upstream_get tag)
[ -n "$commit" ] || die "no commit= in $UPSTREAM_FILE"
IMAGE=${RUNTIME_IMAGE:-openplc-qnx-runtime:$tag}
PAYLOAD=${PAYLOAD_DIR:-$REPO_ROOT/demo/tank/payload}
HOLD=${HOLD_S:-60}
LOG=${RUN_LOG:-$REPO_ROOT/results/linux/tank-running.log}
CONTAINER="openplc-qnx-runtime-run-$$"
python3 "$REPO_ROOT/scripts/payload.py" check "$PAYLOAD" || die "no valid payload in $PAYLOAD (run scripts/editor-build.sh)"

if [ "${1:-}" = "--build" ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  free_gb=$(df -P -BG / | awk 'NR==2 {gsub("G","",$4); print $4}')
  [ "$free_gb" -ge "${REF_MIN_FREE_GB:-20}" ] || die "only ${free_gb} GB free on /"
  git -C "$UPSTREAM_DIR" cat-file -e "$commit^{commit}" 2>/dev/null \
    || die "upstream commit $commit not in $UPSTREAM_DIR (run scripts/fetch-upstream.sh)"
  echo "building $IMAGE from the upstream Dockerfile" >&2
  git -C "$UPSTREAM_DIR" archive "$commit" | docker build -q --build-arg "RUNTIME_VERSION=$tag" -t "$IMAGE" - >/dev/null
fi

cleanup() { docker rm -fv "$CONTAINER" >/dev/null 2>&1 || true; }
trap cleanup EXIT
docker run -d --name "$CONTAINER" -p 127.0.0.1::8443 "$IMAGE" >/dev/null
port=$(docker port "$CONTAINER" 8443/tcp | head -n 1 | sed 's/.*://')

out=$(mktemp)
rc=0
python3 "$REPO_ROOT/scripts/runtime-check.py" --url "https://127.0.0.1:$port" --payload "$PAYLOAD/program.zip" \
  --hold "$HOLD" > "$out" 2>&1 || rc=$?

mkdir -p "$(dirname "$LOG")"
{
  echo "# Tank program payload on the Linux reference runtime (not QNX)"
  echo "# uname: $(docker exec "$CONTAINER" uname -a 2>/dev/null || echo unavailable)"
  echo "# upstream: $tag $commit"
  echo "# repo: $(git -C "$REPO_ROOT" rev-parse HEAD)"
  echo "# payload: $(grep -E '^(program_md5|program_zip_sha256|editor_version|strucpp_version)=' "$PAYLOAD/MANIFEST.txt" | tr '\n' ' ')"
  echo "# generated: $(date -u +"%Y-%m-%d %H:%M:%SZ")"
  echo "# Educational prototype, not for controlling real machinery."
  cat "$out"
  echo "# runtime log (last lines):"
  docker logs "$CONTAINER" 2>&1 | tail -n 15 | sed 's/^/#   /'
  echo "# exit: $rc"
} > "$LOG"
rm -f "$out"
cat "$LOG"
exit "$rc"
