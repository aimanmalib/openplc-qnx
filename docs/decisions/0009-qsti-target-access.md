# ADR 0009: Reach the QSTI target as qnxuser with sudo

- Status: accepted
- Date: 2026-12-01

## Context

The G0 inventory of the QNX 8.0 Quick Start Target Image (`results/qnx/g0-inventori.log`) found four facts
that the port skeleton (ADR 0007) and the codelab draft (ADR 0008) did not assume:

- The image refuses SSH logins as root for every user (`PermitRootLogin no` in
  `/etc/ssh/sshd_config.d/98-qnx_qsti.conf`). Its own user `qnxuser` is in the `sudo` group.
- A non-interactive SSH command starts with `PATH=/proc/boot:/system/bin`. clang, `apk`, `tar` and `sudo`
  are in `/usr/bin`, and sudo resets PATH to `secure_path=/usr/bin`.
- SSH accepts passwords, and the image's default password is published with it.
- sudo asks for the user's password on a stock image.

## Decision

- Scripts log in as the image's user and never turn root logins on. `scripts/lib-qnx.sh` gives every
  command an explicit PATH (`qnx_ssh`) and runs root steps as a script on the standard input of
  `sudo -n sh -s` (`qnx_root`). `-n` makes sudo fail with one line instead of waiting for a password.
- The lab VM allows `qnxuser` to use sudo without a password. That rule is installed by the lab tooling
  outside this repository, only in the VM's writable layer, and a clean layer does not have it.
- After the key is installed, `scripts/target-keyonly-ssh.sh` turns password logins off with a
  `sshd_config.d/10-key-only.conf` drop-in and checks from the host that the server offers only
  `publickey`. The guest's host key is pinned on the host.
- The codelab tells readers to log in as `qnxuser` and use `sudo`, the way the image is meant to be used.
  It does not ask anyone to open root logins.
- The T5 clean-image run (slice P18) deletes the lab's sudo rule first, so sudo asks for a password as on a
  stock image, and answers through `SUDO_ASKPASS` with the documented default password. The codelab is
  then tested the way a reader runs it.

## Consequences

- `scripts/build-qnx.sh`, `scripts/soak.sh` and the repository copy (`qnx_push_repo`) go through sudo.
- On a stock image the scripts stop at the first root step until the user's sudo works without a
  terminal (for example a sudoers rule like the lab's). The codelab's interactive path does not need it.
- Undo: delete the drop-in on the target (`/etc/ssh/sshd_config.d/10-key-only.conf`) and reload sshd; the
  scripts keep working with passwords allowed.
