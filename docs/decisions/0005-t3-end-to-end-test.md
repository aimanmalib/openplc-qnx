# ADR 0005: How T3 drives the runtime, and what "starts from the initial state" means

- Status: accepted
- Date: 2026-11-29

## Context

T3 is the end-to-end test of a running runtime: first user, login (JWT), upload, compile, start,
Modbus TCP read and write, a read through the debug WebSocket, stop, and (item P4 of the red-team review) a check that
stop then start begins the program again from its initial state. It must run unchanged on the Linux
reference now and on QNX later, where I cannot assume pip packages on the host side of the test.

Three things shaped it:

1. Since ADR 0004 the tank inputs come from a Modbus TCP remote device at 127.0.0.1:5020, as seen
   from the runtime. Something has to serve that address before the plant simulator (P4) exists.
2. The debug interface is Socket.IO on `/api/debug`. Upstream's `docs/DEBUG_PROTOCOL.md` describes an
   older frame layout; the handler at the pinned tag (`core/src/plc_app/debug_handler.c`) is the
   reference: 0x44 takes (array, element) pairs and returns a scan counter, 0x42 forces or releases
   a variable, 0x45 returns the program MD5 and a byte-order marker.
3. My first stop/start check used the latched pump output. It passed or failed from run to run: on
   the first scan after start the input image is zero until the remote device polls the plant again,
   so a level of 0 switches the pump on and the latch holds it. That is correct PLC behaviour, not a
   state leak, so a located output cannot be the observable.

## Decision

- `tests/e2e/modbus.py` is a stdlib Modbus TCP client plus a plant stub (input register 0 and
  discrete inputs, settable with function codes 6 and 5). The runner copies it into the runtime's
  container and starts it on 5020. It is a test fixture; the demo's plant simulator stays P4's job.
- `tests/e2e/debugws.py` is a stdlib WebSocket (RFC 6455) and Socket.IO v4 client. It uses the
  WebSocket transport, not long polling, so the test exercises the path the Editor uses.
- `tests/e2e/t3.py` takes addresses, thresholds and variable names from `demo/tank/program.json`
  and the payload's `debug-map.json`. Each output check waits until the runtime publishes the input
  it was given, then checks again a few cycles later, so "stays on" cannot pass on a stale read.
- Modbus write is checked on a coil the program does not use (FC5, read back with FC1); the
  program's own outputs are overwritten every cycle.
- Stop/start: change `LOW_LEVEL` through the debug WebSocket (force, then release), stop, start,
  and require the variable to read its declared initial value again. No input or output touches it,
  so the result does not depend on scan timing. This is the observable the red-team review asks for (a
  program variable read through the debug WebSocket) and does not need `/proc`.
- `scripts/t3report.py` renders the JSON results as Markdown; `scripts/linux-t3.sh` runs it all on
  the Linux reference image and writes `results/linux/T3.md`.

## Consequences

- On QNX (P9) the same `t3.py` runs from the host through the lab's forwarded ports; the plant stub
  runs on the target. Only the runner differs.
- The REST helpers moved from `scripts/runtime-check.py` to `scripts/rtclient.py`, shared by both.
- The scan counter is recorded in the report but is not a pass condition.

## Rollback

Delete `tests/e2e/`, `scripts/linux-t3.sh`, `scripts/t3report.py` and `results/linux/T3.md`;
`scripts/runtime-check.py` keeps working with `rtclient.py`.
