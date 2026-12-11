# ADR 0046: qnx_resmgr is the first plugin, so a STOP disarms the scan watchdog first

- Status: accepted
- Date: 2026-12-12
- Revises: ADR 0040 (where the disarm happens in the stop order)

## Context

`scripts/qnx-upload-after-kill.sh` showed a REST `stop-plc` answered `STOP:OK` while the status
stayed `RUNNING`, after `kill -9` of the REST server and the reattach. I first read it as a
problem of the reattached core (ADR 0015 item 4, ADR 0032). It is not. The same STOP fails on a
fresh core with no kill, as soon as the loaded program enables the `modbus_slave` plugin (the tank
program over Modbus does).

The core's own log, read through `runtime-logs`:

1. `PLC State: TRANSITIONING_TO_STOP`, the task thread stops, outputs forced to 0.
2. `Stopping all plugins...`, `Stopping plugin 1/6: modbus_slave`.
3. Then `PLC runtime process died unexpectedly (exit code -9)` and a restart; the new core boots
   `RUNNING`. `openplc-wd` records one more trip with reason `no-beat`.

The core stops plugins in `plugins.conf` order. The installer appended `qnx_resmgr` as the last
row. Its `stop_loop()` is what disarms the watchdog (ADR 0040). Once the task thread is gone,
`cycle_end()` sends no more pulses, and upstream's `modbus_slave` stop is allowed to wait up to
15 s (10 s graceful, 5 s forced). The watchdog counts the missing beats, trips, and kills the core
before `qnx_resmgr` is reached. The REST server's runtime manager then starts a new core, which
loads the program and runs it. So the PLC never stops.

The upload after the kill "worked" for the same reason: its STOP tripped the watchdog and the new
core loaded the new program.

## Decision

`port/qnx/install-qnx.sh` lists `qnx_resmgr` as the first plugin row:

- A new `plugins.conf` gets it before the first upstream row, with a comment that names this ADR.
- An existing `plugins.conf` is rewritten on every install with only that row moved to the front.
  The row is kept as it is (an upload may have changed its enabled field), comments stay, and the
  file keeps its owner (`cat >`), because the non-root service writes it on upload (ADR 0035).
  Running it twice gives the same file.
- An upload keeps the order: upstream's `PluginsConfiguration.to_file` writes rows back in the
  order it read them.

So on a STOP the disarm comes right after the task threads stop, before any plugin that may be
slow to stop. On start, `qnx_resmgr` registers first; the watchdog stays `waiting` and arms only
on the first beat, so a slow start of another plugin does not trip it.

Rejected:

- A longer watchdog limit. It would hide a real stall for as long as the slowest plugin may take,
  and the limit is what makes the watchdog useful.
- A core patch to stop plugins in reverse order. Upstream code, and it changes the order for every
  plugin, not only ours.
- Disarming from the core's state change. A plugin has no hook for it; it would need a core patch.

## Evidence

- `tests/unit/test_port_skeleton.py`: a new `plugins.conf` has `qnx_resmgr` as its first row, and
  `--plugins-first` moves it in an old-layout file, keeps the row, the comments and one note, and
  is idempotent. Both tests fail on the installer before this change.
- `results/qnx/upload-selepas-kill.log`: REST stop and start on the first core, then `kill -9` of
  the REST server, the reattach, an upload, and stop and start on the reattached core. The last
  check compares the watchdog's trip count before and after. States only, no times.

## Consequences

- The open item recorded in the build log for P31 is closed by a port change, not a core patch.
- Any plugin added later that must act before others on STOP has to be listed before them too.
