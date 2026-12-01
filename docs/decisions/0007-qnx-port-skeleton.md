# ADR 0007: QNX port skeleton (installer, service, settings, resmgr plugin stub)

- Status: accepted; the service part is replaced by ADR 0011 (the QSTI has no OpenRC)
- Date: 2026-11-29

## Context

Slice P5 lays out the port before the QNX target is online: the installer and service (PRD 4.8), host scripts
that drive the target, the `qnx_resmgr` plugin stub (PRD 4.5, red-team P5) and the English codelab outline
(PRD 4.10, red-team P6). Nothing here has run on QNX yet; the choices below are the ones that do not depend on it.

## Decision

- **One settings file.** `port/qnx/openplc-qnx.conf` (shell `KEY=value`) holds paths, apk package names,
  compilers, enabled plugins, service name and ports. The installer, the OpenRC service (from its copy in
  `/etc/openplc-qnx.conf`) and `scripts/lib-qnx.sh` all read it, so no script hard-codes these values.
- **Plain `sh` installer.** `port/qnx/install-qnx.sh` must run before `apk` has installed bash, so it is plain
  `sh`. Steps: packages, pinned upstream tag (commit checked against `UPSTREAM`), `git am` of `patches/`,
  native build (`CC`/`CXX` from the settings; clang first, PRD 4.4 #2), venv with `--system-site-packages`
  plus upstream's `manage_plugin_venvs.sh` for enabled Python plugins, generated QNX `plugins.conf`, service.
  Each step checks its result first, so a second run skips finished work. `--dry-run` prints the steps and
  `--plugins-conf` prints the generated plugins.conf; both run on any host and are unit tested.
- **Service runs the server directly.** OpenRC `supervise-daemon` runs `venvs/runtime/bin/python3 -m webserver.app`
  in the install prefix, which is what upstream `start_openplc.sh` ends with. The checks that script makes
  (installed marker, root) move to `start_pre` and the installer; the venv setup it does moves to the installer.
  If QSTI does not use OpenRC, P11 switches mechanism and records it here. (2026-12-01: it does not;
  see ADR 0011.)
- **Lock taken by the plugin.** PRD 4.5 says the cycle hooks copy under `mutex_take`/`mutex_give`. At v4.3.2 the
  runtime already holds its buffer mutex while it calls `cycle_start`/`cycle_end` (upstream
  `core/src/drivers/README.md`), and there is no separate take/give call in `plugin_runtime_args_t`. The plugin
  therefore only takes its own shadow lock (priority inheritance, fixed-size copies), which keeps the PRD's
  intent: the resource manager thread never touches runtime buffers, and the scan never waits on a client.
- **Inputs the plugin owns.** `cycle_start` writes only addresses a client has written at least once, so an
  idle `/dev/openplc` does not overwrite inputs from another plugin. The README still says not to share them.
- **Lifecycle proof on the host.** `plugins/qnx_resmgr/tests/lifecycle.c` loads, starts, stops, cleans up and
  unloads the plugin 25 times with its thread running; removing the `stop_loop()` call from `cleanup()` makes it
  crash, which is the failure red-team P5 describes. `scripts/resmgr-lifecycle.sh` runs it against the upstream
  checkout and keeps `results/linux/resmgr-lifecycle.log`; it is not a unit test because a clean `git archive`
  has no upstream headers, and a skipped test would read as green. The same harness runs on the target in P12a.
- **Draft patches stay internal.** Planned hunks for PRD 4.4 items 1-12 are notes outside the repository until
  each one is proven by a real error on the target; `patches/` stays empty.

## Consequences

- `tests/linux-reference/run-baselines.sh` reads its selection from `$CONF` (default unchanged), so
  `scripts/run-tests-qnx.sh` runs the same T1/T2 selection on QNX.
- `scripts/soak.sh` records states only (service, `plc_main`, `watchdog_fault`), no timing figures (PRD M1).
- Rollback: the skeleton is new files; removing them leaves the Linux reference work unchanged.
