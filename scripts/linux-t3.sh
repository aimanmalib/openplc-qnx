#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run T3 (tests/e2e/t3.py) on the upstream runtime (pinned tag) in a throwaway Linux container and
# write results/linux/T3.md. Linux reference only: no QNX software is involved.
#
# The runtime image is the one scripts/linux-run-payload.sh builds from the upstream Dockerfile.
# The plant stub (tests/e2e/modbus.py) runs inside the same container, where the payload's remote
# device expects it (127.0.0.1:5020).
# Env: RUNTIME_IMAGE (default openplc-qnx-runtime:<tag>), PAYLOAD_DIR (default demo/tank/payload),
#      T3_REPORT (default results/linux/T3.md).
set -euo pipefail
# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "$0")/lib-upstream.sh"

command -v docker >/dev/null || die "docker not found"
tag=$(upstream_get tag)
commit=$(upstream_get commit)
IMAGE=${RUNTIME_IMAGE:-openplc-qnx-runtime:$tag}
PAYLOAD=${PAYLOAD_DIR:-$REPO_ROOT/demo/tank/payload}
REPORT=${T3_REPORT:-$REPO_ROOT/results/linux/T3.md}
CONTAINER="openplc-qnx-t3-$$"
docker image inspect "$IMAGE" >/dev/null 2>&1 || die "no image $IMAGE (run scripts/linux-run-payload.sh --build)"
python3 "$REPO_ROOT/scripts/payload.py" check "$PAYLOAD" >/dev/null || die "no valid payload in $PAYLOAD"

work=$(mktemp -d)
cleanup() { docker rm -fv "$CONTAINER" >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT
docker run -d --name "$CONTAINER" -p 127.0.0.1::8443 -p 127.0.0.1::502 -p 127.0.0.1::5020 "$IMAGE" >/dev/null
port() { docker port "$CONTAINER" "$1/tcp" | head -n 1 | sed 's/.*://'; }
docker cp "$REPO_ROOT/tests/e2e/modbus.py" "$CONTAINER:/tmp/plant-stub.py" >/dev/null
docker exec -d "$CONTAINER" python3 /tmp/plant-stub.py serve --port 5020

rc=0
python3 "$REPO_ROOT/tests/e2e/t3.py" --url "https://127.0.0.1:$(port 8443)" --modbus "127.0.0.1:$(port 502)" \
  --plant "127.0.0.1:$(port 5020)" --payload "$PAYLOAD/program.zip" --out "$work/t3.json" || rc=$?

docker logs "$CONTAINER" > "$work/runtime.log" 2>&1 || true
mkdir -p "$(dirname "$REPORT")"
python3 "$REPO_ROOT/scripts/t3report.py" --results "$work/t3.json" \
  --title "T3 end-to-end, Linux reference runtime (not QNX)" \
  --uname "$(docker exec "$CONTAINER" uname -a 2>/dev/null || echo unavailable)" \
  --upstream "$tag $commit" --repo "$(git -C "$REPO_ROOT" rev-parse HEAD)" \
  --runtime-log "$work/runtime.log" > "$REPORT"
echo "wrote $REPORT (t3 exit $rc)" >&2
exit "$rc"
