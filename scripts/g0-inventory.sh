#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# G0 inventory of the QNX target: versions of the toolchain the port is built with, and the
# platform facts the port depends on (service manager, paths, headers, libraries, limits).
# Read-only, except a scratch directory under /tmp on the target for a small C probe.
#
#   scripts/g0-inventory.sh [log-name]      default log name: g0-inventori
#
# Writes results/qnx/<log-name>.log with the standard header. Each check prints the command
# it ran ("> ...") and its output, so every fact in the port notes points at a line here.
# Exit 1 with one line when the target is offline. See scripts/lib-qnx.sh for env settings.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

name=${1:-g0-inventori}
case "$name" in *[!A-Za-z0-9._-]*|"") die "log name may only use letters, digits, '.', '_' and '-'" ;; esac

qnx_require_target
mkdir -p "$RESULTS_QNX"
log="$RESULTS_QNX/$name.log"

# Prelude for the target shell: `c` prints a command, runs it and prints its exit code when not 0.
# shellcheck disable=SC2016  # expands on the target
C_FN='c() { echo "> $*"; sh -c "$*" 2>&1; r=$?; [ "$r" = 0 ] || echo "(exit $r)"; }'

user_part() {
  echo "$C_FN"
  cat <<'EOF'
echo "## login"
c 'id'
c 'uname -m; uname -r; uname -v'
echo "## toolchain"
c 'cc --version | head -n 2'
c 'ls -l /usr/bin/cc /usr/bin/c++'
c 'cat /usr/bin/gcc /usr/bin/g++'
c 'cmake --version | head -n 1'
c 'make --version | head -n 1'
c 'git --version'
c 'pkgconf --version'
echo "## python"
c 'python3 --version'
c 'python3 -m pip --version'
c 'python3 -m venv --help >/dev/null && echo "venv: available"'
c 'pkg-config --modversion python3-embed'
c 'command -v python3-config'
echo "## packages"
c 'apk --version'
c 'apk info | wc -l'
c 'cat /etc/apk/repositories'
c 'for p in git cmake make clang python3 python3-dev py3-pip openssl bash pkgconf curl; do apk info -e "$p" >/dev/null 2>&1 && echo "$p: installed" || echo "$p: not installed"; done'
echo "## predefined macros"
c 'echo | cc -dM -E -x c - | grep -E "^#define (__QNX__|__QNXNTO__|__x86_64__|__clang_major__) "'
c 'printf "#include <unistd.h>\n" | cc -dM -E -x c - | grep -E "_POSIX_THREAD_PRIO_INHERIT |_POSIX_THREAD_PRIORITY_SCHEDULING |_POSIX_MEMLOCK "'
echo "## headers and libraries the upstream core uses"
c 'for h in sys/prctl.h sys/sysinfo.h sys/epoll.h sys/socket.h sys/mman.h; do printf "#include <%s>\n" "$h" | cc -E -x c - >/dev/null 2>&1 && echo "$h: found" || echo "$h: not found"; done'
c 'd=$(mktemp -d /tmp/g0.XXXXXX) && echo "int main(void){return 0;}" > "$d/m.c" && for l in dl rt pthread socket m; do cc "$d/m.c" -o "$d/m" -l$l >/dev/null 2>&1 && echo "-l$l: links" || echo "-l$l: does not link"; done; rm -rf "$d"'
echo "## commands the upstream scripts call"
c 'nproc'
c 'getconf _NPROCESSORS_ONLN'
c 'test -r /proc/meminfo && echo "/proc/meminfo: readable" || echo "/proc/meminfo: not present"'
c 'pidin info | head -n 2'
c 'for x in openrc rc-service rc-update supervise-daemon start-stop-daemon slay pidin on ln date ps; do p=$(command -v "$x") && echo "$x: $p" || echo "$x: not found"; done'
echo "## filesystem"
c 'ls -ld /etc /system /opt /var /tmp /usr/opt'
c 'ls -ld /run'
c 'ls -d /etc/init.d /etc/rc.d /etc/startup'
c 'df -h /data /usr'
echo "## accounts"
c 'grep -E "^(root|qnxuser):" /etc/passwd | cut -d: -f1,3,4,6,7'
c 'id root'
EOF
}

# Compiled and run on the target as the login user (C source on stdin).
probe_c() {
  cat <<'EOF'
#include <sched.h>
#include <stdio.h>
#include <sys/socket.h>
#include <unistd.h>
int main(void) {
  printf("sched_get_priority_min(SCHED_FIFO)=%d\n", sched_get_priority_min(SCHED_FIFO));
  printf("sched_get_priority_max(SCHED_FIFO)=%d\n", sched_get_priority_max(SCHED_FIFO));
  printf("sysconf(_SC_NPROCESSORS_ONLN)=%ld\n", sysconf(_SC_NPROCESSORS_ONLN));
  printf("sysconf(_SC_PHYS_PAGES)=%ld\n", sysconf(_SC_PHYS_PAGES));
#ifdef MSG_NOSIGNAL
  puts("MSG_NOSIGNAL: defined");
#else
  puts("MSG_NOSIGNAL: not defined");
#endif
  return 0;
}
EOF
}

# Runs as root through sudo; reads only.
root_part() {
  echo "$C_FN"
  cat <<'EOF'
echo "## as root (sudo)"
c 'id -u'
c 'sshd -T 2>/dev/null | grep -E "^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication) "'
c 'ls /etc/ssh/sshd_config.d'
c 'grep -E "^Defaults[[:space:]]+secure_path" /etc/sudoers'
EOF
}

{
  qnx_log_header
  echo
  echo "## PATH of a non-interactive SSH command, before scripts/lib-qnx.sh sets its own"
  # shellcheck disable=SC2016  # expands on the target
  ssh -F "$QNX_CFG" -o BatchMode=yes "$QNX_HOST" 'echo "$PATH"'
  user_part | qnx_ssh "sh -s"
  echo "## C probe (source in scripts/g0-inventory.sh)"
  # shellcheck disable=SC2016  # expands on the target
  probe_c | qnx_ssh 'd=$(mktemp -d /tmp/g0.XXXXXX) && cat > "$d/p.c" && cc -Wall -o "$d/p" "$d/p.c" && "$d/p"; r=$?; rm -rf "$d"; exit $r' \
    || echo "(probe exit $?)"
  echo
  root_part | qnx_root
} 2>&1 | tr -d '\r' > "$log"
grep -q '^# uname -a: QNX ' "$log" || die "the log header has no QNX uname line: $log"
echo "log: $log"
