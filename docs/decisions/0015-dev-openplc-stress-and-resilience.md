# ADR 0015: Stress and resilience tests for /dev/openplc, and what they found

- Status: accepted
- Date: 2026-12-01
- Builds on ADR 0013 (service under slm) and ADR 0014 (/dev/openplc)

## Context

Slice P12b (PRD 4.5 and 4.7) asks for proof that the `qnx_resmgr` plugin holds up beyond
the functional test: stop/start while clients hold files open, two processes at once, the tank
plant running on the target through `/dev/openplc`, and three resilience scenarios: (a) `kill -9`
of the REST server, (b) low-priority load, (c) the stop input (simulated) written through the file.
The cut rule was: not passing by 9 Dec = drop the resource manager from the default.

## Decision

One host script, `scripts/qnx-resmgr-stress.sh`, runs everything on the target from the committed
tree and writes two logs with the standard header:

- `results/qnx/resmgr-tekanan.log`
  - `tests/lifecycle ./libqnx_resmgr.so --hold-open` as root: 25 load/start/stop/unload pairs.
    In each pair a child process opens `status` and `ix/0.0` under the test mount point. On even
    pairs it waits, on odd pairs it keeps reading `status` while the plugin stops. A `SIGALRM`
    after 15 s turns any hang into a failure.
  - The tank program is uploaded with `conf/qnx_resmgr.json` (ADR 0014), then
    `plugins/qnx_resmgr/tests/rw2.sh` runs two processes, 1,000 write/read cycles each, on
    `iw/1` and `iw/2` (the program reads only `iw/0`), also reading `qx/0.0` and `status`.
- `results/qnx/tangki-devfs.log`: `demo/tank/tests/devfs-scenarios.sh` as root. It starts
  `plant.py --io devfs` on the target and samples the files once a second. In the normal stretch
  the pump is seen on and off, the level stays within the thresholds plus a margin, the alarm
  stays off and the PLC stays `RUNNING`. Then (c), (b) with four busy loops at priority 5
  (`on -p`), and (a) with a check that the same `plc_main` process runs before and after.

Bounds, priorities and durations are environment settings at the top of each script. The logs
print only pass/fail lines, level ranges and pids. No cycle count, rate or time is published
(PRD M1): the cycle counter is only checked to grow.

## What the runs found

1. **`pread()` gets `ENOSYS`.** `io_read` answers `_IO_XTYPE_NONE` only. The first version of the
   busy holder used `pread()`, so it stopped before the plugin did and the check failed. The
   harness now uses `lseek()` + `read()`. Shell `read`, `cat` and Python `read_text()` all use
   plain reads, so nothing else changes. Offset reads stay out of scope.
2. **Held descriptors fail cleanly.** All 25 stops returned with a client holding files open,
   busy or idle. Afterwards every stale read and write failed with `EBADF` and nothing hung.
   `_RESMGR_DETACH_ALL` plus destroying the channel is enough. The plugin needs no other change.
3. **Scenario (a): the PLC survives the REST server.** After `kill -9` of the server, `plc_main`
   keeps running (`/dev/openplc/status` says `RUNNING` 2 s later). The slm supervisor restarts the
   server, and upstream's `runtimemanager.py` finds the existing core ("Found existing PLC runtime
   process") and reattaches to it. The tank keeps regulating through all of it.
4. **Open issue: a program upload after (a) stalls.** Uploading to the reattached core compiles,
   but the core stays `TRANSITIONING`: `/dev/openplc` is gone (the plugin stopped cleanly), no PLC
   task thread is left, and the embedded Python `modbus_slave` thread `run_server` stays
   `REPLY`-blocked on the core's own `epoll-mgr` thread. Reproduced in 3 of 3 runs. The core's log
   lines after the reattach go nowhere, because its log client is still connected to the old
   server's socket, so the cause is not known yet. Normal uploads, with no server kill before
   them, never stalled in this slice or before it. `openplc-ctl restart` recovers: the `SIGTERM`
   stop takes the core down too, and the same upload then reaches `RUNNING`. The log records the
   stall as `INFO` with the thread list. It is not counted as a failure, and the recovery is checked.
   Resolved by ADR 0032 (patch 0009): a blocking log write to the killed server's connection held the
   logger's mutex.

## Consequences

- The resource manager stays in the default configuration. P12b passes before the 9 Dec cut.
- `port/qnx/status-port.json` names the stress evidence. The service line names the open issue.
- Every run of the script ends with `openplc-ctl restart` and an upload, so the lab image is left
  with the tank `RUNNING`, `qnx_resmgr` on and `modbus_master` off.
- Follow-up (not done here): repeat (a) plus an upload on the Linux reference. That tells us if the
  stall is upstream behaviour or a QNX difference (the `epoll` emulation). Either result is a
  candidate upstream issue. Under PRD K5 none is opened before the owner decides.

## Undo

Delete `scripts/qnx-resmgr-stress.sh`, `plugins/qnx_resmgr/tests/rw2.sh`,
`demo/tank/tests/devfs-scenarios.sh` and the `--hold-open` block in `tests/lifecycle.c`. Nothing
in the plugin or the port changed for this slice.
