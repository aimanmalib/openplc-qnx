# qnx_resmgr: the PLC I/O image as files under /dev/openplc

A native OpenPLC Runtime v4 plugin for QNX 8.0. When finished, any QNX process or shell script
can read the PLC outputs and set PLC inputs with plain `read` and `write`:

| Path | Read | Write |
|---|---|---|
| `/dev/openplc/status` | `key=value` lines | refused |
| `/dev/openplc/ix/<byte>.<bit>` | `0` or `1` | `0` or `1` sets the input |
| `/dev/openplc/iw/<n>` | 0..65535 | sets the input word |
| `/dev/openplc/qx/<byte>.<bit>`, `/dev/openplc/qw/<n>` | last output after a scan | refused (`EACCES`) |

Educational prototype, not for controlling real machinery.

## Status

Skeleton. The lifecycle and the shadow image are in place and tested on a Linux host; the
resource manager itself (`resmgr_attach`, `io_open`, `io_read`, `io_write`) is added on the QNX
target, where the headers live.

## Design

- **Shadow image.** Clients only touch a private copy of the I/O. `cycle_start` copies inputs
  that a client has written into the runtime buffers; `cycle_end` copies outputs out. The runtime
  already holds its buffer mutex around both hooks, so the plugin only takes its own shadow lock:
  a priority-inheritance mutex held for fixed-size copies. A slow client cannot hold up a scan.
- **Inputs it owns.** An input address is written by this plugin only after a client wrote it
  once. Do not map the same addresses from another input plugin.
- **Lifecycle.** The service thread starts in `start_loop` and is stopped and joined in
  `stop_loop`; `cleanup` stops it too. The runtime calls `cleanup`, `dlclose`, `dlopen` and
  `init` on every PLC start, so no thread may outlive `cleanup`.
- **Priority.** The resource manager thread runs at a fixed low priority below every PLC task, on
  a channel that does not take on the priority of the client that sends to it, so client traffic
  cannot raise it above the scan threads.

Settings (mount point, file mode, address ranges, thread priority) are in `qnx_resmgr.json`.

## Build and test

```sh
make OPENPLC_SRC=/opt/openplc-runtime            # on the target
make OPENPLC_SRC=../../upstream test             # lifecycle harness on a Linux host
```

`tests/lifecycle.c` loads and unloads the plugin 25 times in a row with the thread running, and
checks the shadow image rules (`ENOENT` for addresses out of range, `EINVAL` for bad values).
`scripts/resmgr-lifecycle.sh` runs it and writes `results/linux/resmgr-lifecycle.log`.
