#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Test upstream psutil (qnx-ports/psutil, branch qnx-7.2.2) on the QNX target before and after the
# fixes in docs/upstream/psutil/. Both trees are built on the target (setup.py build_ext --inplace)
# and checked with scripts/psutil-probe.py, which runs the Process calls OpenPLC uses:
#   results/qnx/psutil-upstream-sebelum.log   the branch head as it is
#   results/qnx/psutil-upstream-selepas.log   the same head with the patches applied
# The system python3-psutil package is not touched; the trees live in a temporary directory.
#
#   scripts/qnx-psutil-upstream.sh <psutil-clone>
#
# <psutil-clone> is a git clone of qnx-ports/psutil; the test uses its origin/qnx-7.2.2.
# See scripts/lib-qnx.sh for the target settings.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

clone=${1:?usage: scripts/qnx-psutil-upstream.sh <psutil-clone>}
ref=${PSUTIL_REF:-origin/qnx-7.2.2}
patches=("$REPO_ROOT"/docs/upstream/psutil/*.patch)
[ -e "${patches[0]}" ] || die "no patches in docs/upstream/psutil/"

qnx_require_target
mkdir -p "$RESULTS_QNX"
work=$(mktemp -d)
remote=$(qnx_ssh 'mktemp -d /tmp/psutil-up.XXXXXX' | tr -d '\r')
[ "${remote#/tmp/psutil-up.}" != "$remote" ] || die "could not make a directory on the target"
trap 'rm -rf "$work"; qnx_ssh "rm -rf $remote" || true' EXIT

head_sha=$(git -C "$clone" rev-parse "$ref")
mkdir -p "$work/sebelum" "$work/selepas"
git -C "$clone" archive "$head_sha" | tar -x -C "$work/sebelum"
git -C "$clone" archive "$head_sha" | tar -x -C "$work/selepas"
for p in "${patches[@]}"; do
  git -C "$work/selepas" apply --whitespace=nowarn "$p" || die "$(basename "$p") does not apply to $head_sha"
done
cp "$REPO_ROOT/scripts/psutil-probe.py" "$work/"
tar -c -C "$work" sebelum selepas psutil-probe.py | qnx_ssh "tar -x -f - -C $remote"

rc=0
for side in sebelum selepas; do
  log="$RESULTS_QNX/psutil-upstream-$side.log"
  {
    qnx_log_header
    echo "# psutil: qnx-ports/psutil $head_sha ($ref)"
    if [ "$side" = selepas ]; then
      for p in "${patches[@]}"; do echo "# patch: docs/upstream/psutil/$(basename "$p")"; done
    else
      echo "# patch: none"
    fi
    echo "# system package: $(qnx_ssh 'apk info -v 2>/dev/null | grep "^python3-psutil-"' | tr -d '\r')"
    echo
    echo "## build (setup.py build_ext --inplace, last lines)"
    # shellcheck disable=SC2016  # $? is read on the target
    qnx_ssh "cd $remote/$side && python3 -s setup.py build_ext --inplace > build.out 2>&1; echo \"build exit \$?\"; tail -n 3 build.out" \
      | tr -d '\r' | sed "s#$remote/$side#<tree>#g"
    echo
    echo "## probe"
    qnx_ssh "cd $remote && python3 -s psutil-probe.py $side" | tr -d '\r' | sed "s#$remote/$side#<tree>#g" \
      || true
  } > "$log" 2>&1
  grep -q '^# [0-9]* PASS / 0 FAIL$' "$log" || { [ "$side" = selepas ] && rc=1; }
  echo "$side: $(grep '^# [0-9]* PASS' "$log" || echo 'no summary') -> ${log#"$REPO_ROOT"/}"
done
exit "$rc"
