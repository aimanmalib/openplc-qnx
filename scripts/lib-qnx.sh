# SPDX-License-Identifier: GPL-3.0-only
# shellcheck shell=bash
# Shared helpers for scripts that drive the QNX target over SSH. Sourced, not executed.
#
# Env: OPENPLC_QNX_SSH_CONFIG (ssh config with the target alias; default
# ~/.local/state/openplc-qnx/ssh_config), OPENPLC_QNX_HOST (alias, default qnx-makmal).
# Port settings (install paths) come from port/qnx/openplc-qnx.conf.

# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-upstream.sh"

QNX_CFG=${OPENPLC_QNX_SSH_CONFIG:-$HOME/.local/state/openplc-qnx/ssh_config}
QNX_HOST=${OPENPLC_QNX_HOST:-qnx-makmal}
QNX_CONF=${OPENPLC_QNX_CONF:-$REPO_ROOT/port/qnx/openplc-qnx.conf}
RESULTS_QNX=${RESULTS_QNX:-$REPO_ROOT/results/qnx}

# shellcheck source=port/qnx/openplc-qnx.conf
. "$QNX_CONF"

qnx_ssh() { ssh -F "$QNX_CFG" -o BatchMode=yes "$QNX_HOST" "$@"; }

# qnx_require_target: stop with exit 1 and one line when the target does not answer.
qnx_require_target() {
  bash "$REPO_ROOT/scripts/sasaran.sh" hidup >&2 || exit 1
}

# qnx_log_header: the four header lines every results/qnx log starts with (PRD 4.6).
qnx_log_header() {
  local repo_sha
  repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || echo unknown)
  git -C "$REPO_ROOT" diff --quiet HEAD 2>/dev/null || repo_sha="$repo_sha (working tree modified)"
  echo "# uname -a: $(qnx_ssh 'uname -a' | tr -d '\r')"
  echo "# upstream: $(upstream_get tag) $(upstream_get commit)"
  echo "# repo: $repo_sha"
  echo "# utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
}

# qnx_push_repo: copy the committed tree (git archive HEAD) to OPENPLC_PORT_DIR on the target.
qnx_push_repo() {
  git -C "$REPO_ROOT" archive --format=tar HEAD \
    | qnx_ssh "mkdir -p '$OPENPLC_PORT_DIR' && tar -x -f - -C '$OPENPLC_PORT_DIR'" \
    || die "could not copy the repository to $QNX_HOST:$OPENPLC_PORT_DIR"
}
