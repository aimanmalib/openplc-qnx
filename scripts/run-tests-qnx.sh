#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run the upstream T1 (tests/host/run.sh) and T2 (pytest) suites on the QNX target, with the
# same selection as the Linux reference (tests/linux-reference/suites.conf), and copy the raw
# output back to results/qnx/<name>/ next to a header file. Reports are rendered from these
# files by scripts/testreport.py.
#
#   scripts/run-tests-qnx.sh [name]                 default name: tests
#   scripts/run-tests-qnx.sh --report-only [name]   re-render T1.md/T2.md from the copied output
#
# Then writes results/qnx/T1.md and T2.md with scripts/testreport.py; failures are explained by
# the reviewed rules in port/qnx/test-exceptions.json (edit the rules there, not the reports).
# Needs the runtime installed on the target (scripts/build-qnx.sh) and a committed tree.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

report_only=0
if [ "${1:-}" = --report-only ]; then report_only=1; shift; fi
name=${1:-tests}
case "$name" in *[!A-Za-z0-9._-]*|"") die "name may only use letters, digits, '.', '_' and '-'" ;; esac

out="$RESULTS_QNX/$name"
EXCEPTIONS=${OPENPLC_TEST_EXCEPTIONS:-$REPO_ROOT/port/qnx/test-exceptions.json}

render_reports() {
  local hdr=$out/header.txt upstream repo generated junit=() xml n platform note common
  [ -f "$hdr" ] && [ -f "$out/t1.log" ] || die "no test output in $out (run without --report-only first)"
  upstream=$(sed -n 's/^# upstream: //p' "$hdr")
  repo=$(sed -n 's/^# repo: //p' "$hdr")
  generated=$(sed -n 's/^# utc: //p' "$hdr")
  platform="QNX 8.0 target (QSTI in QEMU), test programs and the runtime built on the target"
  note="Upstream suites at the pinned commit with patches/ applied, run on the target by \
scripts/run-tests-qnx.sh with the selection in tests/linux-reference/suites.conf. Raw output: results/qnx/$name/. \
Educational prototype, not for controlling real machinery."
  common=(--platform "$platform" --note "$note" --env "$out/env.txt" --upstream "$upstream"
          --repo "$repo" --generated "$generated" --exceptions "$EXCEPTIONS")
  python3 "$REPO_ROOT/scripts/testreport.py" t1 --log "$out/t1.log" \
    --title "T1: upstream host C++ tests (tests/host/run.sh) on QNX" "${common[@]}" > "$RESULTS_QNX/T1.md"
  for xml in "$out"/t2-*.xml; do
    [ -e "$xml" ] || die "pytest wrote no JUnit file (see $out/console.log)"
    n=$(basename "$xml" .xml); n=${n#t2-}
    junit+=(--junit "$n=$xml")
  done
  python3 "$REPO_ROOT/scripts/testreport.py" t2 "${junit[@]}" \
    --title "T2: upstream pytest suites on QNX" "${common[@]}" > "$RESULTS_QNX/T2.md"
  echo "wrote $RESULTS_QNX/T1.md and $RESULTS_QNX/T2.md"
}

if [ "$report_only" = 1 ]; then render_reports; exit 0; fi
qnx_require_target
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
# TMPDIR is the physical path: on the QSTI /tmp is a link to /data/var/tmp, and symlink() through
# that link returns ENOSYS (ADR 0012).
# shellcheck disable=SC2029
qnx_ssh "mkdir -p $tmp/tmpdir && TMPDIR=\$(cd $tmp/tmpdir && pwd -P) && export TMPDIR &&
  tar -c -f - -C '$OPENPLC_PREFIX' --exclude=./build --exclude=./venvs --exclude='./webserver/*.pem' . |
  PATH='$OPENPLC_VENV/bin':\$PATH PYTHONPATH=$tmp/pylib \
  CONF='$port/suites.conf' WORK=$tmp/work OUT=$tmp/out \
  bash '$port/run-baselines.sh'; echo \"run-baselines exit=\$?\"" | tee "$out/console.log"
qnx_ssh "tar -c -f - -C $tmp/out ." | tar -x -f - -C "$out" \
  || die "could not copy the test output back from $QNX_HOST"
echo "results: $out"
render_reports
