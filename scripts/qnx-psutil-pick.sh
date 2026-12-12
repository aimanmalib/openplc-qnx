#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Check on the QNX target that port/qnx/psutil-patch.sh fixes both QNX psutil packages:
#   r1      the image's python3-psutil (source tag qnx-release-7.2.2-r1)
#   alpha3  the same package with psutil/_psqnx.py from tag qnx-7.2.2_alpha3, which
#           qnx-ports/aports#951 made the package source (only that file differs, so the
#           compiled module of the image is the one alpha3 builds)
# For each: the probe on the package as it is, the patch the picker chose, the probe on the
# patched copy. Writes results/qnx/psutil-pick.log. The system package is not touched.
# Exit 0 when the picker chose a patch for both and both patched copies give the same probe
# result. Two probe lines stay FAIL on both: an exited process read through the C module
# reports AccessDenied, which needs the psutil/arch/qnx/proc.c part of docs/upstream/psutil/
# (the venv copy is Python only); the installer's own check does not depend on them.
#
#   scripts/qnx-psutil-pick.sh <psutil-clone>
#
# <psutil-clone> is a git clone of qnx-ports/psutil with its tags. See scripts/lib-qnx.sh.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

clone=${1:?usage: scripts/qnx-psutil-pick.sh <psutil-clone>}
tag=qnx-7.2.2_alpha3
qnx_require_target
mkdir -p "$RESULTS_QNX"
work=$(mktemp -d)
remote=$(qnx_ssh 'mktemp -d /tmp/psutil-pick.XXXXXX' | tr -d '\r')
[ "${remote#/tmp/psutil-pick.}" != "$remote" ] || die "could not make a directory on the target"
trap 'rm -rf "$work"; qnx_ssh "rm -rf $remote" || true' EXIT

mkdir -p "$work/port"
git -C "$clone" show "$tag:psutil/_psqnx.py" > "$work/_psqnx-alpha3.py" || die "no $tag in $clone"
cp "$REPO_ROOT"/port/qnx/psutil-patch.sh "$REPO_ROOT"/port/qnx/psutil-qnx*.patch "$work/port/"
cp "$REPO_ROOT/scripts/psutil-probe.py" "$work/"
tar -c -C "$work" port _psqnx-alpha3.py psutil-probe.py | qnx_ssh "tar -x -f - -C $remote"

log="$RESULTS_QNX/psutil-pick.log"
rc=0
{
  qnx_log_header
  echo "# system package: $(qnx_ssh 'apk info -v 2>/dev/null | grep "^python3-psutil-"' | tr -d '\r')"
  echo "# alpha3: psutil/_psqnx.py from qnx-ports/psutil $(git -C "$clone" rev-parse "$tag^{commit}") ($tag)"
  # shellcheck disable=SC2016  # the $(...) runs on the target
  qnx_ssh "cd $remote && src=\$(python3 -s -c 'import os, psutil; print(os.path.dirname(psutil.__file__))') \
    && mkdir -p pkg-r1 pkg-alpha3 site-r1 site-alpha3 && cp -R \"\$src\" pkg-r1/psutil \
    && cp -R \"\$src\" pkg-alpha3/psutil && cp _psqnx-alpha3.py pkg-alpha3/psutil/_psqnx.py" \
    || die "could not copy the system psutil on the target"
  for pkg in r1 alpha3; do
    echo
    echo "## $pkg: package as it is"
    qnx_ssh "cd $remote && python3 -s psutil-probe.py pkg-$pkg" | tr -d '\r' || true
    echo
    echo "## $pkg: port/qnx/psutil-patch.sh"
    qnx_ssh "cd $remote && sh port/psutil-patch.sh pkg-$pkg/psutil site-$pkg" | tr -d '\r' | sed 's/^/chosen: /' \
      || { echo "chosen: none"; rc=1; }
    echo
    echo "## $pkg: patched copy"
    qnx_ssh "cd $remote && python3 -s psutil-probe.py site-$pkg" | tr -d '\r' || true
  done
} > "$log" 2>&1
patched=$(awk '/^## .*: patched copy/{on=1; next} /^## /{on=0} on && /^(PASS|FAIL)/{sub(/ -- .*/, ""); print}' "$log")
[ "$(printf '%s\n' "$patched" | sort | uniq -c | awk '$1 != 2' | wc -l)" -eq 0 ] || rc=1
grep '^# [0-9]* PASS' "$log" || true
echo "psutil-pick: exit $rc -> ${log#"$REPO_ROOT"/}"
exit "$rc"
