#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Turn off SSH password logins on the QNX target once your key is installed there. The QSTI
# ships with a published default password, so a guest that other machines can reach should
# accept keys only. Root logins stay closed as the QSTI ships them (PermitRootLogin no).
#
#   scripts/target-keyonly-ssh.sh           install the sshd drop-in, reload sshd, check
#   scripts/target-keyonly-ssh.sh --check   check only; exit 1 while passwords are accepted
#
# Undo on the target: sudo rm /etc/ssh/sshd_config.d/10-key-only.conf, then
# sudo kill -HUP "$(cat /var/run/sshd.pid)". See scripts/lib-qnx.sh for env settings.
set -euo pipefail
# shellcheck source=scripts/lib-qnx.sh
. "$(dirname "$0")/lib-qnx.sh"

mode=install
case "${1:-}" in
  "") ;;
  --check) mode=check ;;
  *) die "unknown option $1 (use --check or nothing)" ;;
esac

qnx_require_target

# sshd takes the first value it reads for each keyword and includes sshd_config.d/*.conf in
# name order, so 10-key-only.conf wins over the image's 98-qnx_qsti.conf.
if [ "$mode" = install ]; then
  qnx_root <<'EOF'
set -eu
f=/etc/ssh/sshd_config.d/10-key-only.conf
if [ "$(sshd -T | sed -n 's/^passwordauthentication //p')" = no ]; then
  echo "sshd already refuses passwords"
else
  printf '%s\n' '# Key logins only. Written by scripts/target-keyonly-ssh.sh (openplc-qnx); delete to undo.' \
    'PasswordAuthentication no' 'KbdInteractiveAuthentication no' > "$f.new"
  chmod 0644 "$f.new"
  mv "$f.new" "$f"
  if ! sshd -t; then rm -f "$f"; echo "sshd -t rejected the drop-in; it was removed"; exit 1; fi
  kill -HUP "$(cat /var/run/sshd.pid)"
  echo "installed $f and reloaded sshd"
fi
EOF
  sleep 2
fi

# The server lists the methods it still allows when a login fails; ask for a password login
# without offering a key or answering any prompt.
out=$(timeout 30 ssh -F "$QNX_CFG" -o BatchMode=yes -o PubkeyAuthentication=no \
  -o PreferredAuthentications=password,keyboard-interactive "$QNX_HOST" true 2>&1 || true)
allowed=$(printf '%s\n' "$out" | sed -n 's/.*Permission denied (\(.*\)).*/\1/p' | tail -n 1)
[ -n "$allowed" ] || die "no 'Permission denied (...)' answer from $QNX_HOST: $(printf '%s' "$out" | tail -n 1)"
echo "sshd on $QNX_HOST allows: $allowed"
case ",$allowed," in
  *,password,*|*,keyboard-interactive,*) die "password logins are still accepted" ;;
esac
