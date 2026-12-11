# ADR 0041: An attack matrix on the target, and two holes it found

- Status: accepted
- Date: 2026-12-12
- Builds on: ADR 0025 (four abilities), ADR 0035 (service without root), ADR 0040 (watchdog)

## Context

ADR 0035 made the service run as user 1100 with four abilities. That says what the runtime has; it
does not show what a user who should not touch the PLC can do. The judges asked for both a security
policy and attacks that are refused.

QNX has a second layer for this, security policies (`secpol`): a compiled policy, loaded at boot,
that gives each process type its abilities and the paths it may attach. The QSTI target has the
`secpol` and `secpolpush` utilities and `libsecpol`, but no `secpolcompile` and no policy loaded
(`/proc/boot/secpol.bin` does not exist). The compiler ships with the SDP on a development host, and
a policy has to be in the boot image. That is a custom image, which is a separate step of this plan.

## Decision

1. **Users and abilities, no secpol for now.** Each process has its own user ID: the runtime and the
   watchdog run as `OPENPLC_NONROOT_ID` with the four abilities (ADR 0035), the advisor as
   `OPENPLC_ADVISOR_ID` with none, and the attacks as `OPENPLC_ATTACKER_ID`, also with none. `slm`
   and the `on` that starts the server stay root. A secpol policy waits for a custom boot image.
2. **`scripts/qnx-attack.sh`.** It installs the committed tree, uploads the tank program and runs
   `scripts/attack-probe.py` on the target three times with `on -u`: as another user, as the advisor,
   and as the service user with the service's abilities (the runtime taken over). Each case tries one
   thing and records the errno name or HTTP code. All must be refused. Afterwards the PLC must be
   `RUNNING` on the same `plc_main`, with the same server and watchdog, the watchdog armed on that
   core and no trip. The log is `results/qnx/serangan.log`; `scripts/attack-table.py` makes the table
   `results/qnx/serangan.md` from it. States and error names only, no times.
3. **Run it on the old build first.** `scripts/qnx-attack.sh --installed` attacks what is installed
   without installing. On the build before this ADR it found two holes
   (`results/qnx/serangan-sebelum.log`):
   - **Any user could take over or disarm the watchdog.** `openplc-wd` accepted `REGISTER` and
     `DISARM` from whoever opened its name (`/dev/name/local/openplc-wd` is mode 0666). A `DISARM`
     left the watchdog idle while the PLC ran: the plugin's beats were then ignored, and a frozen
     core would no longer trip it. The log shows the watchdog not armed after the attacks.
     Fix: the watchdog reads the sender's effective user ID from the kernel (`ConnectClientInfo`) and
     answers `EPERM` unless it is its own user or root (`wd_may_control()`, with a host test).
   - **Any user could read the user database.** Upstream creates `restapi.db`, with the users'
     password hashes, mode 0644. Fix: `openplc-ctl run` sets `OPENPLC_PERSISTENT_DATA_DIR` to
     `OPENPLC_DATA_DIR_MODE` (0700) at every start, as root or not.
4. **ptrace.** QNX has no `ptrace`; a debugger reads and writes a process through `/proc/<pid>/as`.
   The case "read the core's memory" opens that file.

## Consequences

- With the fixes, all 34 cases are refused and the PLC does not notice
  (`results/qnx/serangan.md`).
- The REST API's own login is part of the matrix: upload, stop and create-user without a token get
  HTTP 401.
- Not covered: attacks over the network on the Modbus port (Modbus TCP has no authentication; keep
  the port on a closed network), a root user on the target, and denial of service.
- Undo: `OPENPLC_DATA_DIR_MODE=0755` restores upstream's view of the database. The watchdog check
  has no setting; reverting it means reverting the commit.
