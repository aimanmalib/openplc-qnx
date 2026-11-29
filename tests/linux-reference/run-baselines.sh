#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Runs inside the openplc-qnx-rujukan container. Expects the pinned upstream tree as a tar stream on
# stdin and a writable /out. Writes:
#   /out/env.txt         uname -a, compiler and Python versions
#   /out/t1.log          output of upstream tests/host/run.sh, then a line "exit=<rc>"
#   /out/t2-<suite>.xml  pytest JUnit XML per suite in suites.conf, /out/t2-<suite>.log its console output
set -uo pipefail

CONF=${CONF:-/opt/linux-reference/suites.conf}
WORK=${WORK:-/work}
OUT=${OUT:-/out}

mkdir -p "$WORK/src"
tar -x -C "$WORK/src" || { echo "run-baselines: could not unpack the upstream tree from stdin" >&2; exit 1; }
cd "$WORK/src" || exit 1

{
  echo "uname=$(uname -a)"
  echo "cc=$(cc --version | head -n 1)"
  echo "cxx=$(c++ --version | head -n 1)"
  echo "python=$(python3 --version 2>&1)"
  echo "pytest=$(python3 -m pytest --version 2>&1 | head -n 1)"
} > "$OUT/env.txt"

bash tests/host/run.sh > "$OUT/t1.log" 2>&1
echo "exit=$?" >> "$OUT/t1.log"

ignores=()
timeout_s=60
suites=()
while read -r kind a b; do
  case "$kind" in
    suite) suites+=("$a:$b") ;;
    ignore) ignores+=("--ignore=$a") ;;
    timeout) timeout_s=$a ;;
  esac
done < <(grep -v '^[[:space:]]*\(#\|$\)' "$CONF")

for s in "${suites[@]}"; do
  name=${s%%:*}
  path=${s#*:}
  # -o addopts= drops upstream's --maxfail=3 so the baseline lists every failure, not the first three.
  python3 -m pytest "$path" -o addopts= -o log_cli=false -p no:cacheprovider -q -rfE \
    --continue-on-collection-errors --timeout="$timeout_s" "${ignores[@]}" \
    --junitxml="$OUT/t2-$name.xml" > "$OUT/t2-$name.log" 2>&1
  echo "exit=$?" >> "$OUT/t2-$name.log"
done
exit 0
