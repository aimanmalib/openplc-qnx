# ADR 0013: Start at boot under a second slm instance

- Status: accepted
- Date: 2026-12-01
- Closes the open part of ADR 0011 (boot start)

## Context

ADR 0011 left start at boot open. The QSTI boots with QNX's System Launch and Monitor (`slm`) from
`/proc/boot/slm.cfg`, which is in the read-only boot image. Two places can be changed at run time:

- `/usr/etc/startup/post_startup.sh` (also `/system/etc/startup/`). The image's `slm` runs it as root
  once the root file system and the network are up (`post_start` component). It is on the writable
  `/usr` file system, shipped mode 0555, and no apk package owns it (`apk info --who-owns`).
- `slm` itself can run more than once: `slm -n <path>` gives an instance its own control path. Tried on
  the target: a second instance started its component, restarted it after `kill`, and kept it stopped
  after `slmctl -n <path> "stop <name>"`.

PRD 4.8 asks for a supervised service with start, stop and status.

## Decision

- `install-qnx.sh` writes `/etc/openplc-qnx-slm.xml`: one component, `openplc-runtime`, which runs
  `openplc-ctl run` (the REST server in the foreground; the server starts and watches the PLC core as
  upstream intends).
- `install-qnx.sh` adds one block, between marker comments, before the final `exit 0` of
  `post_startup.sh`. The block calls `openplc-ctl boot`, which starts `slm -n /dev/slm-openplc` with
  `on -d` and returns at once, so boot does not wait for the runtime. The first change keeps a copy
  of the original as `post_startup.sh.openplc-orig`. Running the installer again leaves the file as it
  is.
- `openplc-ctl start|stop` go through `slmctl` when the supervisor is up, so a stop is not undone by
  a restart. Without a supervisor, `start` runs the server alone with `on -d`, as before.
- Every value (on/off, control path, configuration path, slm options, boot script) is in
  `port/qnx/openplc-qnx.conf`. `slm` restarts the server at most 3 times a minute (`-R 3/min`).

## Consequences

- One image file changes. An image update that replaces `post_startup.sh` drops the block; running
  the installer again puts it back.
- `scripts/qnx-clean-install.sh` proves the whole path on a fresh image: install, kill the server once
  and see `slm` restart it, stop, reboot, and wait for the runtime to answer with no command from us
  (`results/qnx/install-bersih.log`).
- Undo: set `OPENPLC_AUTOSTART=no` and run the installer (it removes the block and the slm file), or
  copy `post_startup.sh.openplc-orig` back. Stop our supervisor with `openplc-ctl stop` and then
  `slay` its pid (not `slay slm`: that name also matches the image's own `slm`).
