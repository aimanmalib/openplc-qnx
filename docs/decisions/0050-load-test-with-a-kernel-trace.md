# ADR 0050: Load test with a non-root flood and a kernel trace counted on the host

- Status: accepted
- Date: 2026-12-12
- Extends: ADR 0045 (the CPU hog above the web server)

## Context

ADR 0045 showed that one busy process per CPU above the web server takes that server's CPU but not
the PLC's. Two questions were left: what happens when an ordinary user also floods the Modbus and
REST ports during that load, and what does the kernel itself record about the PLC's threads while
it runs. The answer has to be states and counts. No timing figure is measured or published
(QDL 4.6(i)).

The QSTI image has `tracelogger` but not `traceprinter`, and the SDP host tools are on the owner's
laptop, not reachable from the build host. No QNX header or tool may be copied into this repository.

## Decision

- `scripts/qnx-load-trace.sh` installs the committed tree and uploads the tank program (shared with
  `scripts/qnx-cpuhog.sh` through `qnx_install_tank` in `scripts/lib-qnx.sh`), then:
  - starts `demo/tank/tests/flood.py` as the SSH login user (uid 1000, not root) at priority 13,
    above the hog. Four threads loop: one Modbus "read holding registers" request, then one HTTPS
    GET. It writes counts of requests sent and answered;
  - runs `demo/tank/tests/cpu-hog.sh` as root with `TRACE_KEV` set. Right before the hog starts,
    that script starts `tracelogger` in limited mode (`-F 1 -F 2`: no kernel-call and no interrupt
    classes; a fixed sample length) at the observer's priority, so the hog cannot starve it;
  - copies the `.kev` file to `~/.local/state/openplc-qnx/kev/` (never committed) and reads it with
    `scripts/kev_count.py`.
- `scripts/kev_count.py` is a standard-library reader of the tracelogger file layout as found on the
  QSTI: the text header, the system page, then 16-byte events. It names processes and threads from
  the trace's own name events, and counts:
  - how many times the scan task `TASK0` and the `/dev/openplc` dispatch thread were put on a CPU;
  - the heartbeat pulses sent to `openplc-wd` while a `plc_main` thread was on that CPU, and the
    pulses `openplc-wd` received;
  - the same scan-task count from the event where the last hog was first put on a CPU (event order,
    not time), and the REST server's count over the same events.
  It prints no timestamp, duration or rate. A unit test builds a synthetic trace in the same layout
  (`tests/unit/test_kev_count.py`); it includes a check that the output contains no time unit.
- The class, event and thread-state numbers it uses were read from traces on the QSTI: the thread
  class's running state, the pulse send and receive events, and the process and thread name events.
  They match a process that is known to sleep and wake (the watchdog's own heartbeat thread).

## What the runs found

1. **A crashed REST server could pass as healthy.** In one run, slm logged the runtime component as
   terminated by signal 11 during the hog, and restarted it. The old check, "the REST server answers
   again", passed on the restarted server. `cpu-hog.sh` now compares the REST server's pid before and
   after, and `qnx-load-trace.sh` counts slm's "terminated by uncaught signal" lines before and after
   the run. Either one fails the run.
2. **The crash does not reproduce every time.** On a freshly started lab VM, 2 of 8 runs had it: the
   first run (before the new checks) and 1 of the 7 runs with them, where slm restarted the server
   three times and then left it stopped. In both, the tank stayed in its band, the PLC kept
   running and the watchdog did not trip: the core is a separate process and kept scanning. A REST
   flood alone (no hog, default priority, 90 s) did not crash the server, and free memory stayed flat.
   The recorded log is one of the 6 passing runs; the run count is stated here so it is not hidden.
3. **After a crash, the VM ran out of memory.** Twice, after a run with the crash, free memory read
   with `pidin info` fell close to zero within minutes, and `fork` failed (`Not enough memory`). In
   passing runs, free memory at the start and at the end of a run was the same. Which process holds the
   memory is not known yet; the lab VM was restarted each time.

## Late scans (L3, 12 Dec 2026)

The judges asked for a measure of our own software under the hogs, published as a count. The source is
the OpenPLC runtime's own scan counter, not a QNX timing tool: `scan_cycle_manager.c` counts every scan
of each task (`scan_count`) and every scan that ended after its next cycle was due (`overruns`), and the
REST server returns both in `GET /api/status?include_stats=true`. `demo/tank/tests/scan_stats.py` reads
those two counters only, summed over the program's tasks; the scan and cycle times in the same reply are
dropped and never printed (QDL 4.6(i)).

- The runtime's UNIX socket takes one client and the REST server holds it, so the count goes through
  REST. The REST server runs at priority 10 and gets no CPU under the hog, so `cpu-hog.sh` reads the
  counters at three points: before the normal sample, just before the hogs start, and once the REST
  server answers again after them. The "under the hog" stretch therefore also holds the few scans
  between the hogs ending and the first answer.
- `qnx-load-trace.sh` logs in on the host and hands the bearer token to the target script on its stdin
  (never on a command line or in a log). Either count missing = FAIL (fail closed).
- Each stretch prints `INFO <stretch>: late scans: N of M`. It is INFO, not PASS/FAIL: the count is
  published as it is, also when N > 0. First run: 0 of 1624 before the hog, 0 of 5398 under it.
- Public text gives the count only: no scan or cycle time, no comparison with another OS.

## Consequences

- `results/qnx/beban-trace.log` and `results/qnx/beban-trace.md`: the tank stays in its band under
  the hog and the flood, the watchdog does not trip, and the trace shows the scan task and the
  heartbeat pulses continuing after every hog was on a CPU.
- The intermittent signal 11 in the REST server's process under this load is open; finding it is the next lab task.
  Found: QNX 8.0's epoll used from several threads at once (ADR 0054).
  The PLC core kept scanning and slm restarted the server, which is the separation the port is built
  on, but a crash is a defect, not a feature.

## Undo

Drop `scripts/qnx-load-trace.sh`, `scripts/kev_count.py`, `demo/tank/tests/flood.py` and the
`TRACE_KEV` block in `cpu-hog.sh`. The late-scan count alone: drop `demo/tank/tests/scan_stats.py`, the
`stats`/`late` lines in `cpu-hog.sh` and the token block in `qnx-load-trace.sh`. `qnx_install_tank` can stay: `qnx-cpuhog.sh` uses it.
