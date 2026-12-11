# ADR 0045: A CPU hog above the web server, and the /dev/openplc service at priority 20

- Status: accepted
- Date: 2026-12-12
- Revises: ADR 0014 (the default `service_priority`, 10 → 20)

## Context

Row P6(b) asks for something a judge can see: why QNX for a PLC. ADR 0015 already ran four busy
loops at priority 5, below everything. The harder case is load above the web server: on a general
purpose system that is where a runaway job or a flood of requests sits. The claim to check is that
the PLC keeps the tank in its band while the web server gets no CPU at all, and that the heartbeat
watchdog (ADR 0040) does not trip. No timing figure is measured or published (QDL 4.6(i)).

Priorities on the QSTI, read with `pidin`: the REST server, `pipe`, most system servers and the
core's helper threads at 10; the disk driver `devb-eide` has workers at 15 and others at 10;
io-sock at 21; the PLC task at `SCHED_FIFO` 48; the watchdog threads at 98 to 100.

## What the first runs found

1. **The I/O service starved.** With four busy processes at 12 (one per CPU), the PLC kept scanning
   (the cycle count grew, the watchdog stayed armed), but a read of `/dev/openplc/status` from a
   priority-30 client waited until the hog ended. The `qnx_resmgr` service thread ran at a fixed 10
   (ADR 0014): its channel is `_NTO_CHF_FIXED_PRIORITY`, so the client's priority does not lift it.
   The tank's plant talks through that service, so the level ran out of its band.
2. **Pipes starve too.** The QSTI `pipe` manager runs at 10, so a shell `$(...)` in the observer
   stalled for the whole hog. The loaded stretch is therefore one Python process that only reads
   files, sends HTTPS and sleeps (`demo/tank/tests/hog_watch.py`).
3. **A hog at 15 also stalls the disk.** At 15 the hog shares the CPUs with `devb-eide`'s workers,
   and program starts from disk stall. The hog runs at 12.
4. **`$!` after `on -p … &` is not always the program's pid** on the QSTI ksh. Each hog writes its
   own pid and priority (`os.sched_getparam`; QNX 8's libc has no `getprio`).

## Decision

- `service_priority` defaults to 20 (`qnx_resmgr.json` and the code default). The channel stays
  fixed-priority, so a client still cannot raise the service above the PLC threads. 20 is above
  ordinary processes such as the web server and below io-sock (21) and the PLC task (48). A unit
  test (`tests/unit/test_resmgr_priority.py`) keeps the shipped value, the code default and the hog
  priority in that order; it fails on the old value.
- `scripts/qnx-cpuhog.sh` installs the committed tree, uploads the tank program with `/dev/openplc`
  on, and runs `demo/tank/tests/cpu-hog.sh` as root. The observer and `plant.py` (the simulated
  tank, standing in for the physical process) run at 30. One busy process per CPU runs at 12 and
  ends by itself, so a lost session cannot leave the target loaded. The checks: the service thread
  is at 20; the hog is between the web server and the service; the web server answers before, does
  not answer during, and answers after; the tank stays in its band before, during and after; the
  scan count grows; the watchdog stays armed with no trip. `results/qnx/beban-cpu.log`.
- The tank scenarios share `demo/tank/tests/scenario-lib.sh` (sampling and the band checks);
  `devfs-scenarios.sh` sources it.

## Consequences

- One sentence for "Why QNX": priorities decide, so a busy process above the web server takes that
  server's CPU but not the PLC's, and the watchdog never fires. Counts only, no times.
- A program that maps field I/O through `/dev/openplc` from a process should run that process
  above the load it must survive, as the plant does here.

## Undo

Set `service_priority` back to 10 in `qnx_resmgr.json` and `qnx_resmgr_conf.c` and drop the unit
test; delete `scripts/qnx-cpuhog.sh`, `demo/tank/tests/cpu-hog.sh` and `hog_watch.py`. Inlining
`scenario-lib.sh` back into `devfs-scenarios.sh` is optional.
