# ADR 0025: The runtime without root, with four QNX abilities (stretch R4)

- Status: accepted
- Date: 2026-12-01

## Context

PRD section 3 lists stretch R4: run the PLC core without root, with the smallest set of QNX abilities
(`procmgr_ability`). Upstream runs as root on Linux for `SCHED_FIFO` and `mlockall`; the port's service
does the same (`OPENPLC_SERVICE_USER=root`, ADR 0011). The feature freeze is 10 Dec 23:59 MYT.

QNX gives a process single privileges, called abilities, separately from user ID 0. The QSTI's `on`
utility can start a command as another user (`-u uid:gid`) and keep chosen abilities for the non-root
domain (`-A nonroot,allow,inherit,<ability>`). `inherit` passes them on to children, so `plc_main`, which
the REST server starts, gets them too.

## Decision

- **Measure, do not change the service.** `scripts/qnx-nonroot.sh` stops the root service, runs the
  installed runtime as user and group 1100 (no account, no home) in six cases, and starts the service
  again: no abilities, all abilities in `OPENPLC_NONROOT_ABILITIES`, and that set with each ability left
  out once. Each case records the user IDs of `python3` and `plc_main`, the core state, whether the REST
  server answers, `/dev/openplc/status` and the runtime's own lines about priority, `mlockall`,
  `/dev/openplc` and the Modbus port. Log: `results/qnx/tanpa-root.log`.
- **The set is four abilities**, each needed by one feature, each shown by its "without" case:
  - `priority`: `SCHED_FIFO` 99 and 98 for the watchdog and the dispatcher threads.
  - `mem_lock`: `mlockall`.
  - `pathspace`: `resmgr_attach` of `/dev/openplc`.
  - `able=network/privport`: io-sock lets the process bind the Modbus TCP port 502. This is a dynamic
    ability; the name comes from the `io-sock` binary on the target, and `on -A able=<name>` looks it up.
  With no abilities the core still reaches `RUNNING`, without the watchdog priority, memory lock,
  `/dev/openplc` and Modbus. With all four, no process of the runtime runs as root.
- **One `-A` option per ability.** The QSTI's `on` refuses a second ability name in one comma list
  ("malformed ability spec"). `qnx-nonroot.sh --cases` builds the options; `tests/unit/test_nonroot.py`
  checks their shape.
- **Settings.** User ID and the ability list are in `port/qnx/openplc-qnx.conf`
  (`OPENPLC_NONROOT_ID`, `OPENPLC_NONROOT_ABILITIES`). The case uses a copy of the database in a scratch
  directory; `/run/runtime` and the TLS key's group are given to the user for the case and set back to
  root (`0:0`, key `0600`) after it, which the log's last lines show.

## Why not make the service non-root now

The service, installer, codelab (T5) and video were all checked with the root service. Changing the
service user would mean new ownership rules for the install tree, the database directory, the log, the
key and upload compiles (which write into the install tree), and a fresh T5 and T4, after the material
for judges is done. The measured set is the input for that change. It is a next step in the
submission text (`docs/hantar/HANTAR.md`, "What's next").

## Consequences

- README: one row in the status table and one line under "Where QNX is used"; `EVIDENCE.md`: one row;
  `HANTAR.md`: one evidence line and one next step. The deck is unchanged (it makes no claim about root).
- Undo: delete the script, the test, the two settings and the log; nothing on the target stays changed.
- Educational prototype, not for controlling real machinery.
