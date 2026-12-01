#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the upstream pymodbus test suite on the QNX target against the python3-pymodbus package
# built by scripts/qnx-aports.sh; writes results/qnx/apk-python3-pymodbus-suite.log.
#
#   scripts/qnx-pymodbus-suite.sh
#
# The aport ships options="!check" because pytest-asyncio and pytest-timeout are not packaged
# for QNX. This script fills that gap outside the package: a throwaway venv with
# --system-site-packages, pip installs exactly the two tools named in the "development" extra of
# the release's pyproject.toml, and pytest runs the release's test/ directory while pymodbus is
# imported from the installed package (/usr/lib/python3.*/site-packages). The simulator tests are
# left out: they need aiohttp, which is not packaged for QNX either. Afterwards the packages are
# removed and the venv deleted. Env: OPENPLC_APORTS_WORK (as scripts/qnx-aports.sh).
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

WORK=${OPENPLC_APORTS_WORK:-openplc-aports}
case "$WORK" in *[!A-Za-z0-9._-]*|""|.*) die "OPENPLC_APORTS_WORK is one plain directory name" ;; esac
eval "$(git -C "$REPO_ROOT" show HEAD:aports/extra/python3-pymodbus/APKBUILD | grep -E '^(pkgver|pkgrel|_pyname)=')"
: "${pkgver:?}" "${pkgrel:?}" "${_pyname:?}"

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/apk-python3-pymodbus-suite.log"

remote_part() {
  echo "S=\"\$HOME/$WORK/suite\"; REPO=\"\$HOME/packages/extra\"; DIST='/var/cache/distfiles/$_pyname-$pkgver.tar.gz'"
  echo "APK='python3-pymodbus-$pkgver-r$pkgrel.apk'; TOP='$_pyname-$pkgver'; export S REPO DIST APK TOP"
  cat <<'R'
c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; return $r; }
[ -f "$REPO/x86_64/$APK" ] && [ -f "$DIST" ] || { echo "run scripts/qnx-aports.sh python3-pymodbus first ($APK, $DIST)"; exit 1; }
# One physical directory: /tmp is a link on this image and symlink() through it fails (venv).
rm -rf "$S" && mkdir -p "$S" && cd "$S" || exit 1
# examples/helper.py finds the TLS test certificates only when the checkout directory is named
# "pymodbus" (as in a git clone), so the release tree is unpacked under that name. Only the tests,
# examples and pyproject.toml are unpacked: without the source package next to them, "import
# pymodbus" resolves to the installed package (the next lines print which file it loads).
tar -xzf "$DIST" "$TOP/test" "$TOP/examples" "$TOP/pyproject.toml" && mv "$TOP" pymodbus || exit 1
c "sudo -n apk add -q --repository \"$REPO\" python3-pymodbus python3-pyserial" || exit 1
c 'python3 -m venv --system-site-packages venv' || exit 1
tools=$("$S/venv/bin/python3" - <<'P'
import tomllib
dev = tomllib.load(open("pymodbus/pyproject.toml", "rb"))["project"]["optional-dependencies"]["development"]
print(" ".join(d for d in dev if d.split(">")[0] in ("pytest-asyncio", "pytest-timeout")))
P
)
[ "$(echo "$tools" | wc -w)" = 2 ] || { echo "expected 2 test tools in pyproject.toml, got: $tools"; exit 1; }
c "\"$S/venv/bin/pip\" install -q --disable-pip-version-check '${tools% *}' '${tools#* }'" || exit 1
c '"$S/venv/bin/pip" list --disable-pip-version-check 2>/dev/null | grep -E "^(pytest|pytest-asyncio|pytest-timeout) "'
cd pymodbus || exit 1
c '"$S/venv/bin/python3" -c "import pymodbus; print(pymodbus.__version__, pymodbus.__file__)"'
case $("$S/venv/bin/python3" -c "import pymodbus; print(pymodbus.__file__)" 2>/dev/null) in
  /usr/lib/python3*/site-packages/pymodbus/*) ;;
  *) echo "pymodbus is not imported from the installed package; stopping"; exit 1 ;;
esac
echo "> pytest (simulator tests left out: aiohttp is not packaged for QNX)"
"$S/venv/bin/python3" -m pytest -q -p no:cacheprovider -o addopts= --timeout=120 --tb=line -rfE \
  --ignore=test/simulator --ignore=test/server/test_simulator_api.py --ignore=test/server/test_simulator.py \
  > "$S/pytest.out" 2>&1; prc=$?
grep -E '^(FAILED|ERROR) |^E  |^/.*Error|[0-9]+ (passed|failed)' "$S/pytest.out"
echo "pytest exit=$prc"
cd / && c "sudo -n apk del -q python3-pymodbus python3-pyserial"
rm -rf "$S"
R
}

r=0
{
  qnx_log_header
  echo "# upstream suite of $_pyname $pkgver against the python3-pymodbus package (not published)"
  remote_part | qnx_ssh 'sh -s' || r=$?
  echo "exit=$r"
} > "$log" 2>&1
echo "python3-pymodbus suite: exit=$r -> ${log#"$REPO_ROOT"/}"
exit "$r"
