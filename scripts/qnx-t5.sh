#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# T5 (PRD 4.6): run the English codelab on a fresh QSTI image the way a reader does, and record
# how many minutes it took from the fresh image to a running tank (U5). Run it after the lab image
# was reset and the lab key was installed again (the lab steps are in the operator notes).
#
# The commands are not typed here: scripts/codelab-arahan.py --emit extracts the target blocks of
# the codelab page (ADR 0008), so a wrong command on the page fails this test. Like a reader, the
# script logs in as qnxuser and runs the page as root through "sudo -i". The lab's own sudo rule is
# moved aside first, so sudo works only through the rules the stock image ships (ADR 0020: the
# image's abuild group rule already lets qnxuser use sudo without a password). The rule is put back
# when the script ends.
#
#   scripts/qnx-t5.sh [log-name]      default log name: T5
#
# Settings (env): OPENPLC_QNX_LAB_SUDO_RULE, the lab's sudoers file on the target.
# See scripts/lib-qnx.sh for the rest.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-T5}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac
LAB_RULE=${OPENPLC_QNX_LAB_SUDO_RULE:-/etc/sudoers.d/90-openplc-makmal}
PAGE=codelab/en/run-openplc-on-qnx.md  # relative: the log names no host path
SAVED_RULE=$(dirname "$LAB_RULE")/.t5-saved-$(basename "$LAB_RULE")  # sudo skips names with a dot

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"
T5_DIR=$(qnx_ssh 'echo "$HOME"' | tr -d '\r')/.openplc-t5
[ "${T5_DIR#/}" != "$T5_DIR" ] || die "could not read the home directory of the target user"

step() { printf '\n## %s\n' "$*"; }

restore_rule() {
  printf '[ -e %s ] && mv %s %s; ls %s\n' "$SAVED_RULE" "$SAVED_RULE" "$LAB_RULE" "$LAB_RULE" \
    | qnx_root >/dev/null 2>&1 || echo "could not put $LAB_RULE back: run the lab's key step again" >&2
  qnx_ssh "rm -rf '$T5_DIR'" || true
}

run_all() {
  qnx_log_header
  step "fresh image"
  qnx_ssh 'test ! -e /opt/openplc-runtime' || die "/opt/openplc-runtime exists: reset the lab image first"
  echo "no /opt/openplc-runtime"
  start=$(date -u +%s)

  step "sudo as on a stock image: the lab rule is moved aside"
  qnx_ssh "rm -rf '$T5_DIR'; mkdir '$T5_DIR'"
  echo "mv '$LAB_RULE' '$SAVED_RULE'" | qnx_root
  trap restore_rule EXIT
  qnx_ssh "test ! -e '$LAB_RULE'" || die "$LAB_RULE is still there"
  echo "rules that let qnxuser run sudo now (stock image only):"
  echo 'sudo -l -U qnxuser | sed -n "/may run/,\$p"' | qnx_root
  qnx_ssh 'sudo -k; sudo -n true' || die "sudo needs a password here; this script cannot type it"

  step "codelab page: $PAGE"
  (cd "$REPO_ROOT" && python3 scripts/codelab-arahan.py "$PAGE" --check)
  # the repository is private until the owner opens it, so the git clone block is replaced by a
  # copy of the committed tree (ADR 0008); "apk add git" from the same block still runs
  git -C "$REPO_ROOT" archive --format=tar HEAD | qnx_ssh "cat > '$T5_DIR/repo.tar'"
  {
    printf 't5_replace_get_repo() {\n'
    printf '  apk add git\n'
    printf '  rm -rf ~/openplc-qnx && mkdir ~/openplc-qnx && tar -x -f %s/repo.tar -C ~/openplc-qnx\n' "$T5_DIR"
    printf '}\n'
    (cd "$REPO_ROOT" && python3 scripts/codelab-arahan.py "$PAGE" --emit)
  } | qnx_ssh "cat > '$T5_DIR/codelab.sh'"

  step "run the codelab commands as root (sudo -i, page order)"
  # "sudo -i" starts a login shell, which prints the image's welcome text (it quotes the image's
  # default passwords); everything before the first "== step" line is left out of the log
  qnx_ssh "sudo -k; sudo -n -i sh '$T5_DIR/codelab.sh' </dev/null" 2>&1 \
    | awk '/^== step/ { on = 1 } on { print; next } NR == 1 { print "(login welcome text of the image left out)" }'
  [ "${PIPESTATUS[0]}" -eq 0 ] || die "a codelab command failed (the last == line names the block)"
  echo "codelab commands exit=0"

  step "after the codelab: the tank program is still running"
  printf 'openplc-ctl status\nls /dev/openplc\n' | qnx_root 2>&1
  qnx_ssh "curl -sk https://127.0.0.1:$OPENPLC_HTTPS_PORT/api/ping; echo"
  end=$(date -u +%s)
  echo "U5: $(( (end - start + 59) / 60 )) minutes from the fresh image to the end of the codelab commands"
}

set +e
run_all 2>&1 | tee "$log"
rc=${PIPESTATUS[0]}
if [ "$rc" -eq 0 ]; then
  # the page's commands do not stop on a wrong answer, so the expected answers are checked here
  for want in '"status": *"SUCCESS"' 'RUNNING' 'refused, as expected' 'level 100 pump 1' 'level 900 pump 0'; do
    grep -Eq "$want" "$log" || { echo "missing in the output: $want" | tee -a "$log"; rc=1; }
  done
fi
echo "exit=$rc" >> "$log"
echo "log: $log"
exit "$rc"
