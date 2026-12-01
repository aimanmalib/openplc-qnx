# ADR 0018: The T4 soak run on QNX

- Status: accepted
- Date: 2026-12-01

## Context

PRD section 4.6 T4: the tank program runs for 30 minutes on the target, stays `RUNNING` the whole time and
shows no watchdog fault. PRD K0 M1 forbids publishing timing figures or overrun counts about QNX, so the
log may hold states and pass/fail only. `scripts/soak.sh` (P5) existed but had never run on the target,
and it only checked that a process named `plc_main` was alive.

Upstream v4.3.2 reacts to an unrecoverable watchdog fault by writing the marker file
`/run/runtime/watchdog_fault` and exiting `plc_main`; the REST server then starts it again in safe mode.
So "no fault" has to be seen three ways: no marker, the same `plc_main` process all through, and no fault
line in the runtime log.

## Decision

`scripts/qnx-t4.sh` copies the committed tree to the target, restarts the runtime, uploads the tank
program as the Editor built it (Modbus master on, so the plant's inputs reach the PLC over Modbus TCP) and
waits for `RUNNING`. Then three watchers run side by side for `SOAK_S` seconds (default 1800):

- **service**: `scripts/soak.sh` as root every 60 s: service started, the same `plc_main` pid as the first
  sample, marker file absent (printed as `fault_marker=absent`; the gate refuses the marker's file name in
  `T4.log`). Log name `-` prints samples to stdout so they fold into one log.
- **rest**: `scripts/runtime-check.py --watch` every 60 s: `/api/status` says `RUNNING`. `--watch` is new: log
  in and read the status of the program already running, with no upload or start; zero reads fail.
  The first full run failed here, not in the PLC: from about 15 minutes on every read came back without a
  status, because the runtime's access token expires (Flask-JWT-Extended's default lifetime) and the
  watcher kept the old one. A read answered with HTTP 401 now logs in again with the stored admin and
  reads once more (`test_expired_token_logs_in_again`, red on the old code). The tank and service
  watchers passed in that run.
- **tank**: `demo/tank/tests/soak.py` as the login user on the target: `plant.py --io modbus` for the whole
  run, one look a second, one verdict per 300-sample window (pump seen on and off, level inside the
  thresholds plus a margin, alarm off, both Modbus servers answered). Counts are of samples, not time.

Last, the runtime log lines written after the upload are searched for watchdog lines other than the
start-up priority line. Any of the four failing makes the run fail. The output is `results/qnx/T4.log`.

## Way back

The script only reads the runtime; delete `scripts/qnx-t4.sh`, `demo/tank/tests/soak.py` and the
`--watch` option. `soak.sh` keeps working on its own with a log name.
