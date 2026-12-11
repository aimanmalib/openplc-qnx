# ADR 0040: A heartbeat watchdog in a process of its own

- Status: accepted
- Date: 2026-12-11
- Extends: ADR 0013 (`slm` supervisor), ADR 0014 (`qnx_resmgr`, `/dev/openplc`), ADR 0035 (service without root)

## Context

Upstream OpenPLC v4 has a watchdog thread inside `plc_main`. It catches a scan that overruns, but it
lives in the process it watches: when that process stops being scheduled (a `kill -STOP`, a fault in a
driver it waits on, a lock it never gets), the watchdog stops with it. The REST server's runtime
manager restarts `plc_main` only when the process exits; a process that is alive but stuck is not seen.
In the tank demo with `--io devfs`, a stuck core is worse than a dead one: the plant's read of
`/dev/openplc/qx/0.0` waits on the stuck process, and the last pump value stays in force.

QNX gives cheap tools for this outside the process: named channels (`name_attach`, `name_open`),
pulses that never block the sender, timers that deliver pulses, and a disconnect pulse when a client
process goes away.

## Decision

1. **A separate process, `openplc-wd`** (`port/qnx/watchdog/`). It attaches a name
   (`OPENPLC_WD_NAME`, default `openplc-wd`) and runs a periodic timer that sends it a pulse every
   `OPENPLC_WD_TICK_MS`. The counting logic is in `wd_logic.c`, free of QNX calls, and has a host test
   (`tests/host/wd-logic.c`, run by `tests/unit/test_watchdog.py`).
2. **The plugin beats once per scan cycle.** `qnx_resmgr` already has a `cycle_end()` hook that the
   scan loop calls. It now sends one `MsgSendPulse` to the watchdog there. A pulse is queued by the
   kernel; the scan never waits on the watchdog. A link thread in the plugin finds the watchdog by
   name, sends `REGISTER` (the watchdog takes the pid from the kernel's message info, not from the
   message), and looks for it again if a pulse fails (the watchdog was restarted). The name is the
   `watchdog` key of `qnx_resmgr.json`; an empty name turns the heartbeat off.
3. **States.** `idle` (no PLC) → `waiting` (registered) → `armed` (first beat). A tick that saw no
   beat since the last tick is a miss; `OPENPLC_WD_MISSES` misses in a row trip it. `stop_loop()`
   sends `DISARM` first, so a PLC stopped by the operator is not a fault. An armed PLC whose
   connection closes without `DISARM` (it exited) also trips.
4. **On a trip, safe outputs come first, then the restart.** The watchdog writes
   `OPENPLC_WD_STATE_DIR/state.json` with `"state": "tripped", "safe": true` (temporary file +
   rename), then sends `SIGKILL` to the registered `plc_main` (`OPENPLC_WD_KILL=yes`). The runtime
   manager sees the exit and starts `plc_main` again; the program starts by itself. The trip stays in
   force until the new core's first beat, so the outputs are held safe while the core starts.
5. **Who reads the safe state.** The tank plant and page read the file through
   `tankio.read_outputs()` (`tank.toml [watchdog]`: `state_file`, `safe_outputs` with the pump off).
   While it says `safe`, the plant uses `safe_outputs` and does not read the device at all. A board
   bridge (ADR 0039) reads the same file and drives its pins to the same values.
6. **`slm` watches the watchdog too.** `install-qnx.sh --slm-xml` adds a second component,
   `openplc-ctl watchdog`, when `OPENPLC_WATCHDOG=yes`. It runs as the same user as the server, so its
   `SIGKILL` reaches `plc_main` without the `signal` ability, with `pathspace` (for `name_attach`) and
   `priority` (it runs `SCHED_FIFO` at `OPENPLC_WD_PRIORITY`, above the core's threads, so a core
   spinning at its own priority cannot starve it). A running `slm` keeps the components it started
   with, so `openplc-ctl reload` restarts our `slm` instance after an install changes the file.
7. **No times.** The tick and the miss limit are settings. The watchdog prints state changes only,
   and `scripts/qnx-watchdog.sh` reports PASS/FAIL per check and a count (QDL 4.6(i)).

## Deviation from the plan

The plan line said `slm` restarts `plc_main`. In OpenPLC v4 `plc_main` is the REST server's child, and
the server's runtime manager already restarts it when it exits (and enters safe mode after repeated
crashes). A second restarter would race it, so `slm` watches the server (ADR 0013) and the watchdog,
and the runtime manager restarts the core the watchdog killed.

## Consequences

- A stuck core is now met with safe outputs and a restart; a stopped one is not.
- One more process and one more `slm` component. `OPENPLC_WATCHDOG=no` removes the component; the
  plugin then keeps looking for a watchdog that is not there, which costs one failed `name_open`
  every half second in a thread outside the scan.
- Undo: `OPENPLC_WATCHDOG=no` in `openplc-qnx.conf`, reinstall, `openplc-ctl reload`; or
  `"watchdog": ""` in the program's `qnx_resmgr.json` to stop the beats.
