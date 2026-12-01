#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the upstream T1 (tests/host/run.sh) and T2 (pytest) suites on the QNX target, with the
# same selection as the Linux reference (tests/linux-reference/suites.conf), and copy the raw
# output back to results/qnx/<name>/ next to a header file. Reports are rendered from these
# files by scripts/testreport.py.
#
#   scripts/run-tests-qnx.sh [name]     default name: tests
#
# Needs the runtime installed on the target (scripts/build-qnx.sh) and a committed tree.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-tests}
case "$name" in *[!A-Za-z0-9._-]*|"") die "name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
out="$RESULTS_QNX/$name"
mkdir -p "$out"
qnx_push_repo
qnx_log_header > "$out/header.txt"
port="$OPENPLC_PORT_DIR/tests/linux-reference"
tmp=/tmp/openplc-qnx-tests
reqs=""
for p in $OPENPLC_PLUGINS_ENABLED; do
  reqs="$reqs -r core/src/drivers/plugins/python/$p/requirements.txt"
done
# The suites run with the runtime venv's python3 (the packages the service uses, including the
# patched psutil). The plugin requirements and the test extras go into $tmp/pylib, put first on
# PYTHONPATH; requirements files of non-Python plugins do not exist and are skipped.
# shellcheck disable=SC2029  # the paths are meant to expand here, on the host
qnx_ssh "rm -rf $tmp && mkdir -p $tmp/out && cd '$OPENPLC_PREFIX' &&
  r=''; for f in $reqs; do case \$f in -r) ;; *) if [ -f \$f ]; then r=\"\$r -r \$f\"; fi ;; esac; done &&
  '$OPENPLC_VENV/bin/python3' -m pip install -q --disable-pip-version-check --target $tmp/pylib \
    \$r $OPENPLC_TEST_PIP_EXTRA > $tmp/pip.log 2>&1 || { tail -n 20 $tmp/pip.log; exit 1; }" \
  || die "could not install the test packages on $QNX_HOST"
# shellcheck disable=SC2029
qnx_ssh "tar -c -f - -C '$OPENPLC_PREFIX' --exclude=./build --exclude=./venvs . |
  PATH='$OPENPLC_VENV/bin':\$PATH PYTHONPATH=$tmp/pylib \
  CONF='$port/suites.conf' WORK=$tmp/work OUT=$tmp/out \
  bash '$port/run-baselines.sh'; echo \"run-baselines exit=\$?\"" | tee "$out/console.log"
qnx_ssh "tar -c -f - -C $tmp/out ." | tar -x -f - -C "$out" \
  || die "could not copy the test output back from $QNX_HOST"
echo "results: $out"
