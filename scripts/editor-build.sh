#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
#
# Build demo/tank/payload/ with the OpenPLC Editor AppImage, headless (xvfb-run + Playwright Electron).
# The Editor version comes from UPSTREAM (editor_version); the AppImage is downloaded from the
# Editor's GitHub release and extracted once (no FUSE needed).
#
# Environment:
#   OPENPLC_QNX_STATE  state folder outside the repo (default: $HOME/.local/state/openplc-qnx)
#   PROJECT_SRC        Editor project to build (default: demo/tank/editor/tank-st)
#   PAYLOAD_OUT        output folder for program.zip + MANIFEST.txt (default: demo/tank/payload)
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state="${OPENPLC_QNX_STATE:-$HOME/.local/state/openplc-qnx}"
editor_dir="$state/editor"

value() { sed -n "s/^$1=//p" "$repo/UPSTREAM" | head -n 1; }
version="$(value editor_version)"
editor_url="$(value editor_url)"
[ -n "$version" ] || { echo "editor-build: editor_version is empty in UPSTREAM" >&2; exit 2; }
for tool in xvfb-run node npm; do
  command -v "$tool" >/dev/null || { echo "editor-build: $tool is not installed" >&2; exit 2; }
done

appimage="$editor_dir/dl/OpenPLC.Editor-$version.AppImage"
app_root="$editor_dir/app-$version/squashfs-root"
if [ ! -x "$app_root/open-plc-editor" ]; then
  if [ ! -f "$appimage" ]; then
    mkdir -p "$editor_dir/dl"
    curl -fL --retry 3 -o "$appimage.part" \
      "$editor_url/releases/download/v$version/OpenPLC.Editor-$version.AppImage"
    mv "$appimage.part" "$appimage"
  fi
  rm -rf "$editor_dir/app-$version" && mkdir -p "$editor_dir/app-$version"
  chmod +x "$appimage"
  (cd "$editor_dir/app-$version" && "$appimage" --appimage-extract >/dev/null)
fi

driver="$editor_dir/driver"
if [ ! -d "$driver/node_modules/playwright-core" ]; then
  mkdir -p "$driver"
  (cd "$driver" && npm init -y >/dev/null && npm install --no-audit --no-fund playwright-core@1.58.2 >/dev/null)
fi

EDITOR_BIN="$app_root/open-plc-editor" \
PLAYWRIGHT_DIR="$driver" \
PROJECT_SRC="${PROJECT_SRC:-$repo/demo/tank/editor/tank-st}" \
PAYLOAD_OUT="$editor_dir/src" \
WORK_DIR="$editor_dir/work" \
  xvfb-run -a -s "-screen 0 1600x1000x24" node "$repo/scripts/editor-build.mjs" || true
# xvfb-run can exit non-zero after a clean run (seen with Xvfb teardown); the driver's marker decides.
[ -f "$editor_dir/work/build-ok" ] || { echo "editor-build: the Editor build did not finish (see $editor_dir/work)" >&2; exit 1; }

# STruC++ version as the Editor reported it in its Console during this build.
strucpp="$(sed -n 's/.*STruC++ available at version \([0-9.]*\).*/\1/p' "$editor_dir/work/editor-console.txt" | head -n 1)"
python3 "$repo/scripts/payload.py" pack "$editor_dir/src" "${PAYLOAD_OUT:-$repo/demo/tank/payload}" \
  --editor "$version" --appimage-sha "$(sha256sum "$appimage" | cut -d' ' -f1)" --strucpp "$strucpp"
