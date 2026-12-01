# ADR 0014: The /dev/openplc resource manager, and how a program turns it on

- Status: accepted
- Date: 2026-12-01
- Builds on ADR 0007 (plugin skeleton, shadow image, lifecycle)

## Context

Slice P12a turns the `qnx_resmgr` skeleton into a QNX resource manager (PRD 4.5): `status`,
`ix/<byte>.<bit>`, `iw/<n>`, `qx/<byte>.<bit>`, `qw/<n>` under `/dev/openplc`. Three things
found on the QSTI target shaped the code:

1. **`start_loop` returns `int`.** Runtime v4.3.2 declares `plugin_start_loop_func_t` as
   `int (*)(void)` and marks the plugin running only when it returns 0. The skeleton's `void
   start_loop` passed on the Linux host by luck (the return register held 0) but on QNX the runtime
   logged "failed to start (returned 133493248)" and never called `cycle_start`/`cycle_end`.
2. **A program upload decides the enabled plugins.** `plcapp_management.py` enables exactly the
   plugins whose `conf/<plugin>.json` is in the uploaded bundle and disables the rest, so the
   install-time `plugins.conf` line for `qnx_resmgr` is switched off by the first upload.
3. **A resource manager does not resolve its own paths.** Without `_RESMGR_FLAG_SELF` the process
   that attached `/dev/openplc` gets `ENOENT` for it. The runtime never opens its own device, so the
   flag is not used; the lifecycle harness checks the mount from a child process.

## Decision

- `qnx_resmgr_dev.c` (QNX only) attaches the mount point with `_RESMGR_FLAG_DIR` on a channel made
  with `_NTO_CHF_FIXED_PRIORITY | _NTO_CHF_DISCONNECT | _NTO_CHF_UNBLOCK` (name checked in the
  target's `sys/neutrino.h`). The service thread is `SCHED_RR` at `service_priority` from
  `qnx_resmgr.json` (default 10). The runtime runs an IEC task of priority p at `SCHED_FIFO` 49 - p
  (`task_policy.c`), so the tank task (p = 1) is at 48, far above the service thread. Lower the
  value in `qnx_resmgr.json` if a program uses IEC priorities close to 39. It stops on a pulse
  sent from `stop_loop`, is joined, and everything (attach, pulse, dispatch, channel) is released
  before `cleanup` returns.
- `io_open` maps the path onto a fixed node table built from the config; an unknown path is
  `ENOENT`. Opening an output, `status` or a directory for writing is `EACCES` in `io_open`, not
  only through the mode bits, because root ignores mode bits and the runtime's clients are often
  root. Written text that is not `0`/`1` (bits) or 0..65535 (words) is `EINVAL`.
- `status` also reports the PLC state through the runtime's `get_plc_state` callback, called only
  from the service thread as `plugin_types.h` asks.
- Settings are read from the plugin's `config_path` (`qnx_resmgr_conf.c`: flat JSON, unknown keys
  ignored, out-of-range values reject the file and the defaults apply with an error in the log).
- A program that uses `/dev/openplc` carries `conf/qnx_resmgr.json` in its bundle, like any other
  plugin in upstream's model. The committed Editor payload stays byte-for-byte the Editor's output;
  `scripts/payload.py variant` makes the upload bundle with the conf added. For the functional test
  it also drops `conf/modbus_master.json`, so `/dev/openplc` is the only writer of `%IW0`/`%IX0.3`
  (PRD 4.5: addresses are not shared with another input plugin).

## Consequences

- `scripts/qnx-resmgr.sh` → `results/qnx/resmgr-fungsi.log`: build on the target, 25 real attach and
  detach pairs as root, upload, then `plugins/qnx_resmgr/tests/devfs.sh` (tank logic through the
  files, every error case) and a read refused for the login user (mode `0660`, owner root).
- Editor users get `/dev/openplc` only when their program bundle has `conf/qnx_resmgr.json`; the
  codelab (P17) must say so, or upload with `curl` and the variant bundle.
- Not done here: the stress test (P12b: 25 start/stop pairs with clients holding files open, two
  processes writing 1,000 times). Files held open across a PLC stop lose their binding
  (`_RESMGR_DETACH_ALL`); P12b measures what that does to a client.
- Rollback: drop `conf/qnx_resmgr.json` from the bundle (plugin off) or remove `qnx_resmgr` from
  `OPENPLC_PLUGINS_ENABLED` and reinstall.
