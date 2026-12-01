# ADR 0011: Run the runtime on the QSTI without OpenRC

- Status: accepted (boot start: open, slice P11)
- Date: 2026-12-01
- Replaces the service part of ADR 0007

## Context

ADR 0007 planned an OpenRC service and said P11 would switch if the QSTI did not use OpenRC. The G0
inventory shows it does not: the image boots with QNX's System Launch and Monitor (`slm`) from a file in
the read-only boot image, and has no `/etc/init.d`. `openrc` is in the package repositories but is not
the init system. The first runs on the target found three more problems on the way to a running server:

- `/run` does not exist and `/` is read-only. The upstream core keeps its sockets in `/run/runtime`
  (`unix_socket.h`, `log.h`, `task_policy.h`).
- The QNX `python3-psutil` package (7.2.2_alpha-r0) raises `AttributeError` on every `psutil.Process()`
  (`self.self.proc_basic_info()`), so the runtime manager's start-up search for an old `plc_main` crashed
  the server. Three more bugs in the same file showed up while testing the fix.
- The runtime creates its HTTPS certificate with `openssl req ... -addext subjectAltName=...`. On the QSTI
  that command dies with SIGSEGV. The same request with the extension in a config file works.

## Decision

- `port/qnx/openplc-ctl.sh` (installed as `/usr/bin/openplc-ctl`) starts, stops and checks the REST
  server, which starts and watches the PLC core as upstream intends. It links `/run` into the process
  manager's path space with `ln -sP /var/run /run` at every start, starts the server with `on -d` so it
  is not tied to the caller's terminal, and passes `OPENPLC_RUNTIME_DIR` and
  `OPENPLC_PERSISTENT_DATA_DIR` so the database lives in `/var/lib/openplc-runtime`.
- `port/qnx/psutil-qnx.patch` fixes `_psqnx.py` (create_time, num_threads, ppid, cpu_times, and a
  process that exits during `process_iter()`). The installer applies it to a private copy of psutil in the
  runtime venv only when the installed psutil fails, and leaves the system package alone.
- The installer writes the certificate pair the runtime expects, with the same subject and
  subjectAltName, through a config file. The runtime keeps an existing pair.
- Starting at boot is left to slice P11: either a second `slm` instance with our own configuration, or a
  line in the image's start-up script. Both need a test on a clean image.

## Consequences

- No OpenRC files ship. `scripts/soak.sh` asks `openplc-ctl status` and `pidin` instead of `rc-service`.
- The psutil and openssl problems belong to the QNX packages, not to OpenPLC. The patch is ready to be
  offered to `qnx-ports/psutil` when the owner decides about upstream contributions (PRD K5).
- Undo: `openplc-ctl stop`; delete `/usr/bin/openplc-ctl` and the venv copy of psutil.
