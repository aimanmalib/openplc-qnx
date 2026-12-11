# ADR 0035: The service runs without root

- Status: accepted
- Date: 2026-12-11
- Builds on: ADR 0025 (the four abilities, measured)

## Context

ADR 0025 measured the smallest set of QNX abilities the runtime needs as a non-root user
(`priority`, `mem_lock`, `pathspace`, `able=network/privport`) but left the service as root. The
judges' second round asked for the service itself to run without root.

The plan for this step said "Modbus on a port above 1024 (5020)". I did not do that. Port 5020 is
already the tank simulator's Modbus server, which the PLC polls (`demo/tank/program.json`). The
runtime's Modbus server port also lives inside the uploaded program, so another port would mean a new
program build and new T3 and T5 runs and video, all for a port that Modbus clients do not expect.
`able=network/privport` is the QNX answer to this: the right to bind a port below 1024 without being
root. Modbus stays on 502.

## Decision

- **One setting.** `OPENPLC_SERVICE_USER=nonroot` in `port/qnx/openplc-qnx.conf` (`root` keeps
  upstream's way). The user is `OPENPLC_NONROOT_ID` (1100:1100, no account needed) and the abilities
  are `OPENPLC_NONROOT_ABILITIES`, the same values `scripts/qnx-nonroot.sh` measures.
- **Set up as root, then drop.** `openplc-ctl run`, which `slm` starts, links `/run`, makes the
  directories, and hands the service user what the server writes, at every start:
  - the pid file, `/run/runtime`, the database directory and the log;
  - `OPENPLC_SERVICE_WRITABLE` under the install root, with their contents: `build`,
    `core/generated`, `image.conf`, `plugins.conf`, and the TLS key (still mode 0600);
  - `OPENPLC_SERVICE_OWN_DIRS`, the directory alone: the install root and `core`. An upload deletes
    and recreates `core/generated` and writes `image.conf`, `retain.conf` and `vpp_plugins.conf`
    through temporary files in the install root. `install-qnx.sh` takes these two back for root
    before it runs git.
  Then it runs `on -A nonroot,allow,inherit,<ability> ... -u 1100:1100`.
- **The pid file names the server.** With `-A`, the QSTI's `on` spawns the command and waits for it.
  It does not pass on a signal: a `SIGTERM` to `on` leaves the server running with parent 1, as I saw
  on the target. So the child, already user 1100, writes its own pid and `exec`s the server. `stop`
  and `status` talk to the server. `slm` watches `on`, which dies by the same signal as its child, so
  a `kill -9` of the server still counts as a crash and `slm` restarts it.

## Evidence

`scripts/qnx-nonroot.sh` writes two logs. `results/qnx/tanpa-root.log` is the installed service:
`python3` and `plc_main` run as 1100, no runtime process runs as root, `/dev/openplc` is attached,
Modbus listens on 502, the runtime log since the start reports no refused privilege, and after
`kill -9` of the server `slm` starts it again as 1100 on the same `plc_main`.
`results/qnx/tanpa-root-kes.log` keeps ADR 0025's six cases. Two of them, no abilities and no
`network/privport`, show `[Errno 13]` on port 502 on purpose: that is how the log proves the ability
is needed. Before, one log held both.

T3 passes 21 of 21 against this service (`results/qnx/T3.md`), and so does the run after `kill -9`
(`results/qnx/T3-after-kill.md`). The `/dev/openplc` functional test passes too
(`results/qnx/resmgr-fungsi.log`).

Two bugs showed up on the target and are fixed. The first upload as 1100 failed with
`[Errno 13] Permission denied: 'core/generated'`, hence `OPENPLC_SERVICE_OWN_DIRS`. After the
service ran, the installer stopped at `tag v4.3.2 missing`: git as root refuses a repository another
user owns. `install-qnx.sh` now gives `OPENPLC_SERVICE_OWN_DIRS` back to root before git, and a
unit test checks it on `--dry-run`. The installer then ran to the end on that target.

## Limits

- `on` stays as a root process. It only waits for the server.
- The service user owns the install root and `core`, the directories without their files. It can
  rename entries there. A root process that later runs code from the install tree (the installer)
  trusts that tree. Fine for a lab prototype, worth tightening before real use.
- The other on-target scripts (compatibility matrix, advisor, upstream test suites) were last run
  against the root service. They do not depend on the service user, but they were not run again
  for this change.

## Undo

Set `OPENPLC_SERVICE_USER=root` and run `openplc-ctl restart`. The files handed over stay readable
by root.

Educational prototype, not for controlling real machinery.
