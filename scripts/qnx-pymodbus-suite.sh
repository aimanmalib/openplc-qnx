#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run check() of the python3-pymodbus aport on the QNX target: the upstream pymodbus test suite,
# through abuild; writes results/qnx/apk-python3-pymodbus-suite.log.
#
#   scripts/qnx-pymodbus-suite.sh
#
# Two of the checkdepends are not merged in qnx-ports/aports yet: python3-pytest-asyncio (#819) and
# python3-pytest-aiohttp (#995, with aiohttp). This script fills that gap outside the package: pip
# puts those two in a throwaway venv, and abuild sees them through PYTHONPATH. pytest itself and the
# other plugins come from the QNX repository, pyserial from scripts/qnx-aports.sh. abuild -d skips
# only the dependency check; unpack, build and check() are the aport's own. python3 before 3.14.11
# on QNX breaks asyncio writes of several buffers (os.sysconf("SC_IOV_MAX") is -1; fixed in
# qnx-ports/aports#993); on such a target the venv sets the limit the fix uses. Afterwards the packages
# this script added are removed and the directory is deleted. The suite expects 127.0.0.1:502 to be
# free, so stop the OpenPLC runtime first.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

aport=aports/extra/python3-pymodbus
git -C "$REPO_ROOT" diff --quiet HEAD -- "$aport" || die "$aport has changes that are not committed"
eval "$(git -C "$REPO_ROOT" show "HEAD:$aport/APKBUILD" | grep -E '^(pkgver|_pyname)=')"
: "${pkgver:?}" "${_pyname:?}"

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/apk-python3-pymodbus-suite.log"
work=openplc-pymodbus-check
git -C "$REPO_ROOT" archive --format=tar HEAD "$aport" \
  | qnx_ssh "rm -rf \"\$HOME/$work\" && mkdir -p \"\$HOME/$work\" && tar -x -f - -C \"\$HOME/$work\"" \
  || die "could not copy $aport to the target"

remote_part() {
  echo "W=\"\$HOME/$work\"; A=\"\$HOME/$work/$aport\"; export W A"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
cd "$A" || exit 1
netstat -an | grep LISTEN | grep -q '\.502 ' && { echo "port 502 is in use on the target; stop the runtime first"; exit 1; }
need=$(. ./APKBUILD; echo $makedepends $checkdepends); have=python3-installer; pip=
for p in $need; do
  if [ "$p" = python3-pyserial ] || apk search -e "$p" | grep -q .; then have="$have $p"; else pip="$pip ${p#python3-}"; fi
done
[ -n "$pip" ] && echo "not in the QNX repository yet, from pip for this run:$pip"
cp /etc/apk/world "$W/world.before"; apk info -v 2>/dev/null | sort > "$W/before.txt"
c "sudo -n apk add -q --virtual .check-pymodbus --repository \"\$HOME/packages/extra\" $have"; rc=$?
if [ "$rc" = 0 ] && [ -n "$pip" ]; then
  # The C extensions of aiohttp and its helpers are optional.
  AIOHTTP_NO_EXTENSIONS=1 MULTIDICT_NO_EXTENSIONS=1 YARL_NO_EXTENSIONS=1 FROZENLIST_NO_EXTENSIONS=1 PROPCACHE_NO_EXTENSIONS=1
  export AIOHTTP_NO_EXTENSIONS MULTIDICT_NO_EXTENSIONS YARL_NO_EXTENSIONS FROZENLIST_NO_EXTENSIONS PROPCACHE_NO_EXTENSIONS
  c 'python3 -m venv --system-site-packages "$W/tools"' && c "\"\$W/tools/bin/pip\" install -q --disable-pip-version-check$pip"; rc=$?
  PYTHONPATH=$(echo "$W"/tools/lib/python3*/site-packages); export PYTHONPATH
  if python3 -c 'import sys, asyncio.selector_events as s; sys.exit(s.SC_IOV_MAX != -1)'; then
    echo "$(python3 -V): asyncio has SC_IOV_MAX = -1 (fixed in python3 3.14.11, qnx-ports/aports#993); set to 16 for this run"
    echo 'import asyncio.selector_events as s; s.SC_IOV_MAX = 16' > "$PYTHONPATH/sitecustomize.py"
  fi
fi
if [ "$rc" = 0 ]; then
  c 'python3 -m pip list --disable-pip-version-check 2>/dev/null | grep -E "^(pytest|aiohttp|pyserial)"'
  echo "> abuild -d -K unpack prepare build check"
  abuild -m -d -K unpack prepare build check > "$W/check.out" 2>&1; rc=$?
  # No QNX timing figures in the results (QDL 4.6(i)).
  grep -E '^(FAILED|ERROR) |^E  |^rootdir|[0-9]+ workers|[0-9]+ (passed|failed)|>>> ERROR' "$W/check.out" | sed 's/ in [0-9.]*s\( ([0-9:]*)\)\{0,1\}//'
  echo "abuild check exit=$rc"
  [ "$rc" = 0 ] || grep -qE '[0-9]+ passed' "$W/check.out" || tail -n 30 "$W/check.out"
fi
unset PYTHONPATH
cd / && c "sudo -n apk del -q .check-pymodbus"
sudo -n cp "$W/world.before" /etc/apk/world
apk info -v 2>/dev/null | sort | diff "$W/before.txt" - && echo "package list of the target unchanged"
rm -rf "$W"
exit "$rc"
R
}

r=0
{
  qnx_log_header
  echo "# check() of $aport: upstream suite of $_pyname $pkgver (package not published)"
  remote_part | qnx_ssh 'sh -s' || r=$?
  echo "exit=$r"
} > "$log" 2>&1
echo "python3-pymodbus check(): exit=$r -> ${log#"$REPO_ROOT"/}"
exit "$r"
