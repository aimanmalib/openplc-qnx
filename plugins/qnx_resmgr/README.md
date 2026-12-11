# qnx_resmgr: the PLC I/O image as files under /dev/openplc

A native OpenPLC Runtime v4 plugin for QNX 8.0. Any QNX process or shell script can read the PLC
outputs and set PLC inputs with plain `read` and `write`:

| Path | Read | Write |
|---|---|---|
| `/dev/openplc/status` | `key=value` lines: `plugin`, `plc` (`RUNNING`, `STOPPED`, `ERROR`), `cycles`, `version`, ranges | refused (`EACCES`) |
| `/dev/openplc/ix/<byte>.<bit>` | `0` or `1` | `0` or `1` sets the input |
| `/dev/openplc/iw/<n>` | 0..65535 | sets the input word |
| `/dev/openplc/qx/<byte>.<bit>`, `/dev/openplc/qw/<n>` | last output after a scan | refused (`EACCES`) |

Educational prototype, not for controlling real machinery.

## Status

Works on the QNX 8.0 target with the tank demo program: `scripts/qnx-resmgr.sh` builds it there,
uploads the program and runs `tests/devfs.sh` (`results/qnx/resmgr-fungsi.log`).
`scripts/qnx-resmgr-stress.sh` adds the stress run (`results/qnx/resmgr-tekanan.log`: 25 stop/start
pairs while a client holds files open, two processes doing 1,000 write/read cycles each) and the
tank plant on the target through these files with three resilience scenarios
(`results/qnx/tangki-devfs.log`). Decisions: `docs/decisions/0014-dev-openplc-resource-manager.md`,
`docs/decisions/0015-dev-openplc-stress-and-resilience.md`.

Reads answer plain `read()` from the file offset; `pread()` gets `ENOSYS`. After the plugin stops,
a descriptor a client still holds fails with `EBADF` (it does not hang).

```sh
ls /dev/openplc                 # iw  ix  qw  qx  status
echo 100 > /dev/openplc/iw/0    # tank level 100: the program starts the pump
cat /dev/openplc/qx/0.0         # 1
echo 1 > /dev/openplc/ix/0.3    # stop input (simulated): the program stops the pump
```

## Turning it on

A program upload enables exactly the plugins whose `conf/<plugin>.json` is in the uploaded bundle.
A program that uses `/dev/openplc` must carry `conf/qnx_resmgr.json`:

```sh
python3 scripts/payload.py variant demo/tank/payload/program.zip /tmp/program.zip \
  --add conf/qnx_resmgr.json=plugins/qnx_resmgr/qnx_resmgr.json
```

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
- **Priority.** The resource manager thread runs at a fixed priority (`SCHED_RR`,
  `service_priority`, default 20) below the PLC task threads and io-sock, and above ordinary
  processes such as the web server, so a CPU hog above the web server cannot cut the tank's I/O
  (ADR 0045). The channel is created with
  `_NTO_CHF_FIXED_PRIORITY`. Normally a QNX server thread takes on the priority of the client that
  sends to it; here it does not, so a high-priority client cannot raise it above the scan threads.
  With the shadow lock (priority inheritance, fixed-size copies only), the delay a client can add
  to a scan stays bounded.
- **Waiting for a change (`io_notify`, ADR 0043).** `select()`, `poll()` and `ionotify()` work
  on the files. A data file is readable when its value changed since this open file last read it;
  `status` and directories are always readable. Client writes wake the input files; when an output
  changes, `cycle_end` sends the service thread one pulse (never more than one pending) and the
  service thread wakes the armed clients. `tests/notify.c` is an example client in both modes.
- **Errors.** Unknown path `ENOENT`; bad value `EINVAL`; writing an output, `status` or a directory
  `EACCES`, checked in `io_open` too, because root ignores mode bits.

Settings (mount point, file mode, address ranges, thread priority) are in `qnx_resmgr.json`.

## Build and test

```sh
make OPENPLC_SRC=/opt/openplc-runtime TEST_LIBS=-lpthread test   # on the target (as root)
make OPENPLC_SRC=../../upstream test             # lifecycle harness on a Linux host
```

`tests/lifecycle.c` loads and unloads the plugin 25 times in a row with the thread running, and
checks the shadow image rules (`ENOENT` for addresses out of range, `EINVAL` for bad values) and
the settings parser. On QNX as root each pair really attaches and detaches
`/dev/openplc-lifecycle` (`tests/lifecycle.json`); `tests/lifecycle ./libqnx_resmgr.so --hold-open`
repeats the 25 pairs with a child process holding files open through each stop. `tests/devfs.sh` is
the functional test on the target, `tests/notify.sh` the `io_notify` test (with `tests/notify`) and
`tests/rw2.sh` the two-process test. On the Linux host the resource manager is not built and the thread only waits for stop
(`scripts/resmgr-lifecycle.sh` → `results/linux/resmgr-lifecycle.log`).
