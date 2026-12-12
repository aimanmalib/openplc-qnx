#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Rebuild demo/tank/vendor/three-hmi.min.js: the parts of three.js (MIT) that the tank page's 3D view uses
# (ADR 0049), bundled into one minified ES module so web.py serves a single file and the page loads
# nothing from outside. Host tool (needs npm and network); the demo itself only serves the result.
#   bash scripts/vendor-three.sh          rebuild and write demo/tank/vendor/THREE.txt and SUMBER.json
#   bash scripts/vendor-three.sh --check  rebuild into a temporary folder and compare with the committed file
set -euo pipefail

THREE_VERSION=0.187.0
# npm's integrity value for three@0.187.0 (registry dist.integrity); the download must match it.
THREE_INTEGRITY="sha512-Qiu7R+Cmh8CstZsY1uJOSWnVlfo7ZtNLV7mF8Jltk3LB3AtDu9cRZlcnRKkAk8Y4z6KKw35z7Y7Urd7jWY8etA=="
ESBUILD_VERSION=0.28.2
# Upstream tag r187 and the commit it points at (github.com/mrdoob/three.js); written into SUMBER.json.
THREE_TAG=r187
THREE_COMMIT=7e89746a687bb88271253698fa108b1dd59825d0
# What demo/tank/hmi3d.js takes from three.js. A name missing here breaks the 3D view, so the unit test
# demo/tank/tests/hmi3d-state.test.mjs is not enough: tests/unit/test_tank_3d.py checks every THREE.x
# in hmi3d.js is listed.
EXPORTS="BoxGeometry CircleGeometry Color ConeGeometry CylinderGeometry DirectionalLight DoubleSide Group
HemisphereLight MathUtils Mesh MeshStandardMaterial PerspectiveCamera Scene SphereGeometry TorusGeometry
Vector3 WebGLRenderer"

repo=$(cd "$(dirname "$0")/.." && pwd)
out_dir="$repo/demo/tank/vendor"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

(cd "$work" && npm pack "three@$THREE_VERSION" --silent >/dev/null)
tarball="$work/three-$THREE_VERSION.tgz"
got="sha512-$(openssl dgst -sha512 -binary "$tarball" | base64 -w0)"
[ "$got" = "$THREE_INTEGRITY" ] || { echo "three@$THREE_VERSION: integrity $got does not match" >&2; exit 1; }
tar -xzf "$tarball" -C "$work"

printf 'export { %s } from "./package/build/three.module.js";\n' "$(echo "$EXPORTS" | tr -s ' \n' ',' | sed 's/,$//; s/,/, /g')" \
  > "$work/entry.js"
(cd "$work" && npx -y "esbuild@$ESBUILD_VERSION" entry.js --bundle --format=esm --minify --legal-comments=inline \
  --target=es2020 --log-level=warning \
  --banner:js="/* three.js ${THREE_VERSION} (MIT, Copyright 2010-2026 three.js authors), the parts used by demo/tank/hmi3d.js. Built by scripts/vendor-three.sh. */" \
  --outfile=three-hmi.min.js)

if [ "${1:-}" = "--check" ]; then
  cmp -s "$work/three-hmi.min.js" "$out_dir/three-hmi.min.js" && { echo "vendor three.js: up to date"; exit 0; }
  echo "vendor three.js: demo/tank/vendor/three-hmi.min.js differs from a fresh build" >&2
  exit 1
fi

mkdir -p "$out_dir"
cp "$work/three-hmi.min.js" "$out_dir/three-hmi.min.js"
cp "$work/package/LICENSE" "$out_dir/LICENSE"
{
  echo "three.js $THREE_VERSION (npm), $THREE_INTEGRITY"
  echo "bundled with esbuild $ESBUILD_VERSION by scripts/vendor-three.sh"
  echo "sha256 $(sha256sum "$out_dir/three-hmi.min.js" | cut -d' ' -f1)  three-hmi.min.js"
  echo "exports: $(echo "$EXPORTS" | tr -s ' \n' ' ' | sed 's/ $//')"
} > "$out_dir/THREE.txt"
# SUMBER.json: the pin record the repo's vendor check reads (repo, version, tag, commit, SPDX licence, sha256 per file).
python3 - "$out_dir" "$THREE_VERSION" "$THREE_TAG" "$THREE_COMMIT" <<'PY'
import hashlib, json, pathlib, sys
d, versi, tag, komit = pathlib.Path(sys.argv[1]), *sys.argv[2:]
fail = {f: hashlib.sha256((d / f).read_bytes()).hexdigest() for f in ("LICENSE", "THREE.txt", "three-hmi.min.js")}
(d / "SUMBER.json").write_text(json.dumps({
    "nama": "three.js", "repo": "https://github.com/mrdoob/three.js", "versi": versi, "tag": tag, "komit": komit,
    "lesen": "MIT", "sumber": f"https://github.com/mrdoob/three.js/tree/{tag}",
    "dibina": "npm three@" + versi + " build/three.module.js, bundled by scripts/vendor-three.sh", "fail": fail}, indent=2) + "\n")
PY
echo "wrote $out_dir/three-hmi.min.js ($(wc -c < "$out_dir/three-hmi.min.js") bytes)"
