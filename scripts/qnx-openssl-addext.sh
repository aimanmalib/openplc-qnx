#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Reproduce the `openssl req -addext` crash on the QNX target (ADR 0011) and the config-file form
# that works. Both commands run in a temporary directory on the target; the log keeps the exact
# commands, their exit codes and output:
#   results/qnx/openssl-addext.log
#
#   scripts/qnx-openssl-addext.sh
#
# See scripts/lib-qnx.sh for the target settings.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

qnx_require_target
mkdir -p "$RESULTS_QNX"
remote=$(qnx_ssh 'mktemp -d /tmp/ossl-addext.XXXXXX' | tr -d '\r')
[ "${remote#/tmp/ossl-addext.}" != "$remote" ] || die "could not make a directory on the target"
trap 'qnx_ssh "rm -rf $remote" || true' EXIT

addext='openssl req -x509 -newkey rsa:4096 -sha256 -nodes -keyout key.pem -out cert.pem -days 1 -subj /CN=localhost -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"'
cnf="printf '%s\\n' '[req]' 'distinguished_name=dn' 'x509_extensions=v3' 'prompt=no' '[dn]' 'CN=localhost' '[v3]' 'subjectAltName=DNS:localhost,IP:127.0.0.1' > san.cnf"
withcnf='openssl req -x509 -newkey rsa:4096 -sha256 -nodes -keyout key.pem -out cert.pem -days 1 -config san.cnf'

run() {  # run <title> <command>: print the command, its output and exit code
  echo "## $1"
  echo "\$ $2"
  # shellcheck disable=SC2016  # $? is read on the target
  qnx_ssh "cd $remote && rm -f key.pem cert.pem && { $2; } 2>&1; echo \"exit \$?\"" | tr -d '\r' \
    | grep -v '^[.+*]*$' | sed "s#$remote#<dir>#g" || true
  echo
}

log="$RESULTS_QNX/openssl-addext.log"
{
  qnx_log_header
  echo "# apk: $(qnx_ssh 'apk info -v 2>/dev/null | grep -E "^(openssl|libcrypto|libssl)[0-9]*-" | tr "\n" " "' | tr -d '\r')"
  echo
  run "openssl version -a" "openssl version -a"
  run "-addext (crashes)" "$addext"
  qnx_ssh "cd $remote && $cnf"
  echo "## config file (works)"
  echo "\$ $cnf"
  echo
  run "-config san.cnf" "$withcnf"
  run "SAN in the certificate" "$withcnf >/dev/null 2>&1; openssl x509 -in cert.pem -noout -ext subjectAltName"
} > "$log"
echo "wrote $log"
