# SPDX-License-Identifier: GPL-3.0-only
# shellcheck shell=bash
# Shared helpers for scripts that drive the QNX target over SSH. Sourced, not executed.
#
# Env: OPENPLC_QNX_SSH_CONFIG (ssh config with the target alias; default
# ~/.local/state/openplc-qnx/ssh_config), OPENPLC_QNX_HOST (alias, default qnx-makmal),
# OPENPLC_QNX_PATH (PATH set for every command on the target).
# Port settings (install paths) come from port/qnx/openplc-qnx.conf.

# shellcheck source=scripts/lib-upstream.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib-upstream.sh"

QNX_CFG=${OPENPLC_QNX_SSH_CONFIG:-$HOME/.local/state/openplc-qnx/ssh_config}
QNX_HOST=${OPENPLC_QNX_HOST:-qnx-makmal}
QNX_CONF=${OPENPLC_QNX_CONF:-$REPO_ROOT/port/qnx/openplc-qnx.conf}
RESULTS_QNX=${RESULTS_QNX:-$REPO_ROOT/results/qnx}
# A non-interactive SSH command on the QSTI starts with PATH=/proc/boot:/system/bin, and sudo
# uses secure_path=/usr/bin (results/qnx/g0-inventori.log). clang, apk, tar and sudo live in
# /usr/bin, so every command sent to the target sets PATH first.
QNX_PATH=${OPENPLC_QNX_PATH:-/usr/bin:/usr/sbin:/bin:/sbin:/proc/boot:/system/bin}

# shellcheck source=port/qnx/openplc-qnx.conf
. "$QNX_CONF"

qnx_ssh() { ssh -F "$QNX_CFG" -o BatchMode=yes "$QNX_HOST" "PATH=$QNX_PATH; export PATH; $*"; }

# qnx_root: run the sh script read from stdin as root on the target. The QSTI refuses SSH
# logins as root (PermitRootLogin no), so the script goes through sudo as the login user.
# sudo -n never prompts: the lab VM allows it without a password; where sudo wants a password
# it stops with its own one-line error instead of hanging.
qnx_root() {
  { printf 'PATH=%s; export PATH\n' "$QNX_PATH"; cat; } | qnx_ssh "sudo -n sh -s"
}

# qnx_require_target: stop with exit 1 and one line when the target does not answer.
qnx_require_target() {
  bash "$REPO_ROOT/scripts/sasaran.sh" hidup >&2 || exit 1
}

# qnx_log_header: the four header lines every results/qnx log starts with (PRD 4.6).
qnx_log_header() {
  local repo_sha
  repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || echo unknown)
  # results/ is left out: the calling script's tee has already emptied its own tracked log by now,
  # and a log never changes the code it reports on.
  git -C "$REPO_ROOT" diff --quiet HEAD -- . ':(exclude)results' 2>/dev/null \
    || repo_sha="$repo_sha (working tree modified)"
  echo "# uname -a: $(qnx_ssh 'uname -a' | tr -d '\r')"
  echo "# upstream: $(upstream_get tag) $(upstream_get commit)"
  echo "# repo: $repo_sha"
  echo "# utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
}

# qnx_prepend_header HEADER FILE...: put the header lines (qnx_log_header output, kept in a file) on
# top of raw logs copied back from the target, so every results/qnx log starts with them. A file that
# already starts with the header is left alone.
qnx_prepend_header() {
  local hdr=$1 f tmp
  shift
  for f in "$@"; do
    [ -f "$f" ] || continue
    head -n 1 "$f" | grep -q '^# uname -a: ' && continue
    tmp=$(mktemp "$f.XXXXXX")
    cat "$hdr" "$f" > "$tmp" && mv "$tmp" "$f"
  done
}

# qnx_push_repo: replace OPENPLC_PORT_DIR on the target with the committed tree (git archive
# HEAD). The directory is under /opt, which only root may write, so tar runs through sudo.
qnx_push_repo() {
  # shellcheck disable=SC2016  # $1 expands in the shell sudo starts on the target
  git -C "$REPO_ROOT" archive --format=tar HEAD \
    | qnx_ssh "sudo -n sh -c 'PATH=$QNX_PATH; rm -rf \"\$1.new\" && mkdir -p \"\$1.new\" &&
        tar -x -f - -C \"\$1.new\" && rm -rf \"\$1\" && mv \"\$1.new\" \"\$1\"' sh '$OPENPLC_PORT_DIR'" \
    || die "could not copy the repository to $QNX_HOST:$OPENPLC_PORT_DIR"
}

# qnx_tunnel PORT...: one SSH connection through the target alias that forwards a free local port
# to each 127.0.0.1:PORT on the target. Sets QNX_LOCAL_<PORT> to the local port, QNX_HTTPS_URL when
# the runtime's HTTPS port is among them, and closes the tunnel when the calling script exits.
qnx_tunnel() {
  local fwd=() p lp _
  for p in "$@"; do
    lp=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
    printf -v "QNX_LOCAL_$p" '%s' "$lp"
    fwd+=(-L "127.0.0.1:$lp:127.0.0.1:$p")
  done
  ssh -F "$QNX_CFG" -o BatchMode=yes -o ExitOnForwardFailure=yes -N "${fwd[@]}" "$QNX_HOST" &
  QNX_TUNNEL_PID=$!
  # shellcheck disable=SC2064  # the pid is fixed now
  trap "kill $QNX_TUNNEL_PID 2>/dev/null" EXIT
  lp=QNX_LOCAL_$1
  for _ in $(seq 1 30); do
    if (exec 3<>"/dev/tcp/127.0.0.1/${!lp}") 2>/dev/null; then
      lp=QNX_LOCAL_$OPENPLC_HTTPS_PORT
      # shellcheck disable=SC2034  # read by the calling script
      [ -n "${!lp:-}" ] && QNX_HTTPS_URL="https://127.0.0.1:${!lp}"
      return 0
    fi
    kill -0 "$QNX_TUNNEL_PID" 2>/dev/null || die "the SSH tunnel to $QNX_HOST closed"
    sleep 1
  done
  die "the SSH tunnel to $QNX_HOST did not open"
}

# qnx_https_tunnel: qnx_tunnel for the runtime's HTTPS port only (sets QNX_HTTPS_URL).
qnx_https_tunnel() { qnx_tunnel "$OPENPLC_HTTPS_PORT"; }

# qnx_tank_bundle MODE OUT: the Editor-built tank payload with the /dev/openplc plugin on at MODE (octal;
# empty = the committed conf, 0660) and the Modbus master dropped (the tank talks through /dev/openplc).
qnx_tank_bundle() {
  local tmp rc
  tmp=$(mktemp) || return 1
  python3 - "$REPO_ROOT/plugins/qnx_resmgr/qnx_resmgr.json" "$1" "$tmp" <<'PY' || { rm -f "$tmp"; return 1; }
import json, sys
conf = json.load(open(sys.argv[1]))
if sys.argv[2]:
    conf["mode"] = sys.argv[2]
json.dump(conf, open(sys.argv[3], "w"), indent=2)
PY
  python3 "$REPO_ROOT/scripts/payload.py" variant "$REPO_ROOT/demo/tank/payload/program.zip" "$2" \
    --add "conf/qnx_resmgr.json=$tmp" --drop conf/modbus_master.json >/dev/null
  rc=$?
  rm -f "$tmp"
  return "$rc"
}

# qnx_install_tank WORK ADMIN_FILE: install the committed tree on the target (install-qnx.sh, then
# openplc-ctl reload) and upload the tank program with /dev/openplc on (no Modbus master). Prints the
# install steps and the upload verdict only (the helper's own lines carry elapsed seconds); returns
# non-zero when the reload or the upload failed. Leaves the HTTPS tunnel open (QNX_HTTPS_URL).
qnx_install_tank() {
  local work=$1 admin=$2 rc=0
  echo "## install the committed tree, reload the slm supervisor"
  qnx_push_repo
  printf "sh '%s/port/qnx/install-qnx.sh' </dev/null\n" "$OPENPLC_PORT_DIR" | qnx_root > "$work/install.log" 2>&1 \
    || { tail -n 20 "$work/install.log"; return 1; }
  grep -E "^==>" "$work/install.log" | tail -n 4 || true
  echo "openplc-ctl reload" | qnx_root 2>&1 | tail -n 3 || rc=$?
  echo
  echo "## upload the tank program with /dev/openplc on"
  qnx_tank_bundle "" "$work/bundle.zip" || die "could not build the tank bundle"
  qnx_https_tunnel
  python3 "$REPO_ROOT/scripts/runtime-check.py" --url "$QNX_HTTPS_URL" --admin-file "$admin" \
    --payload "$work/bundle.zip" --hold 5 --every 5 > "$work/upload.log" 2>&1 || rc=$?
  grep -E "all RUNNING: (yes|no)|FAIL|[Ee]rror" "$work/upload.log" | sed "s/^.*all RUNNING/status reads all RUNNING/" | tail -n 3 || true
  return "$rc"
}

# qnx_tank_advisor_cmd TAG HOLD_S WEB_PORT ADVISOR_STATE: the target command (for qnx_root) that clears the
# stop input and runs demo/tank/plant.py and web.py (--io devfs) as root and the advisor as
# OPENPLC_ADVISOR_ID, rules only, for HOLD_S seconds. Logs: /tmp/TAG-{plant,web,advisor}.log; the advisor's
# pid: /tmp/TAG-advisor.pid. Used by qnx-video-takes.sh and qnx-demo-record.sh.
qnx_tank_advisor_cmd() {
  printf '%s\n' "cd '$OPENPLC_PORT_DIR/demo/tank' && echo 0 > /dev/openplc/ix/0.3 && rm -f '$4' &&
      { python3 plant.py --io devfs > /tmp/$1-plant.log 2>&1 & p1=\$!;
        python3 web.py --io devfs --port '$3' > /tmp/$1-web.log 2>&1 & p2=\$!;
        ( cd ../advisor && exec on -u '$OPENPLC_ADVISOR_ID' python3 advisor.py --mode rule --count 0 ) \\
          > /tmp/$1-advisor.log 2>&1 & p3=\$!; echo \$p3 > /tmp/$1-advisor.pid;
        sleep '$2'; kill \$p1 \$p2 \$p3 2>/dev/null; wait; echo 'plant.py, web.py and the advisor stopped'; }"
}

# qnx_page_up URL: wait up to 30 s for the tank page to answer through the tunnel; non-zero when it does not.
qnx_page_up() {
  local _
  for _ in $(seq 1 30); do
    curl -fsS -o /dev/null "$1" 2>/dev/null && return 0
    sleep 1
  done
  return 1
}
