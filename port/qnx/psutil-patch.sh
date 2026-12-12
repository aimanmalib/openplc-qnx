#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Copy the installed psutil into a venv and apply the QNX fix that fits its version.
#
#   sh port/qnx/psutil-patch.sh <psutil package dir> <venv site-packages dir>
#
# The QNX python3-psutil package changed its source tag (qnx-ports/aports#951), so one patch
# no longer fits every image. Each patch below is tried on a fresh copy, oldest base first;
# the first that applies cleanly stays and its name is printed. Exit 1 when none applies.
# A failed try is thrown away, because toybox patch keeps the hunks that did apply.
set -u
src=${1:?psutil package dir}
site=${2:?site-packages dir}
here=$(cd "$(dirname "$0")" && pwd)

for p in psutil-qnx.patch psutil-qnx-alpha3.patch; do
  rm -rf "$site/psutil"
  cp -R "$src" "$site/psutil" || { echo "could not copy psutil into $site" >&2; exit 1; }
  if (cd "$site" && patch -p1 -s -f -i "$here/$p") >/dev/null 2>&1; then
    echo "$p"
    exit 0
  fi
done
rm -rf "$site/psutil"
echo "no psutil patch applies to $src (version changed?)" >&2
exit 1
