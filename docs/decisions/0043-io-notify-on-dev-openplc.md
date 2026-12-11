# ADR 0043: io_notify on `/dev/openplc`: wait for a change instead of reading in a loop

- Status: accepted
- Date: 2026-12-12
- Extends: ADR 0031 (advisor outside the PLC loop), the `qnx_resmgr` design in `plugins/qnx_resmgr/README.md`

## Context

A client of `/dev/openplc` that wanted to react to the pump switching had to read `qx/0.0` again
and again. The advisor did that every `interval_s`. The files had no `io_notify` handler, so the
QNX library default answered `select()` and `ionotify()`: a regular file is always readable, and
`select()` returned at once. Waiting on a QNX resource manager is a native feature that a POSIX
file cannot offer, and the device did not have it.

## Decision

1. **"Readable" means "changed since this open file last read it".** Each node keeps a change
   count; an extended OCB keeps the count it saw at its last read (or at open). `io_notify`
   reports `_NOTIFY_COND_INPUT` when the two differ. `status` and the directories keep the
   regular-file rule (always readable). Every file reports output ready: writes never block.
2. **Inputs** change in `io_write`, on the service thread. A write of the value already there is
   not a change.
3. **Outputs** change in the scan. `qnx_shadow_from_runtime()` already copies every output under
   the shadow lock; it now also says whether any value differs. Then `cycle_end()` sends the
   service thread one pulse, unless one is already pending (an atomic flag). The scan never walks
   the notify lists and never waits for a client. The service thread compares each output file
   with the value it saw last and calls `iofunc_notify_trigger()` for the ones that changed.
   The channel keeps `_NTO_CHF_FIXED_PRIORITY`, so the pulse does not raise the service thread.
4. **Armed entries go away with their open file**: `io_close_ocb` calls `iofunc_notify_remove()`.
5. **Example client** `plugins/qnx_resmgr/tests/notify.c`: `select()` mode and `ionotify()` pulse
   mode (the event is registered with `MsgRegisterEvent()` first). `tests/notify.sh` runs 11 cases
   on the target from `scripts/qnx-resmgr.sh`: no change waits until its timeout, a client write
   wakes, the same value again does not, the scan's pump switch wakes both modes, and 25 armed
   opens closed unfired leave nothing behind. Waits are bounded by fixed timeouts; no time is
   measured or printed (QDL 4.6(i)).
6. **The advisor uses it.** `demo/advisor/wake.py` opens the files named in `advisor.toml`
   `wake_on` (pump, alarm) and waits on them with `select()` for at most `interval_s`. A look
   starts at once when the PLC switches the pump. At start it probes: a file that is readable
   right after a read has no io_notify (plain files in tests, an older plugin), so the advisor
   falls back to the interval sleep it had before. `wake_min_s` keeps a flapping output from
   starting looks, and model calls, back to back.
7. **The tank page keeps polling.** Its browser asks the web server for `/api/tank` on a timer.
   An HTTP poll has nothing to wait on, and a push channel to the browser is more than a demo
   needs.

## Consequences

- The scan does one extra compare per output it already copies, and sends a pulse only when an
  output changed.
- A client that opens a file and waits sees the next change, not the current value. It reads
  first if it needs both, as `notify.c` and the advisor do.
- Rollback: delete the `notify` and `close_ocb` handlers and the OCB functions, and the files go
  back to the library default (always readable). The advisor's probe then falls back to its sleep
  by itself.
