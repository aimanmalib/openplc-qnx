<p align="center"><img src="brand/logo-512.png" width="112" height="112" alt="openplc-qnx logo"></p>

<h1 align="center">openplc-qnx</h1>

<p align="center"><b>OpenPLC Runtime v4 ported to QNX 8.0</b> · <i>an open-source PLC, built and running natively on QNX</i><br>
<a href="https://youtu.be/Y_NB6oy-rJg">▶ Video, 135 s</a> · <a href="demo/tank/README.md">Tank demo</a> · <a href="#verify-in-3-steps">Run it</a> · <a href="EVIDENCE.md">Evidence</a> · <a href="docs/deck.pdf">Slides (PDF)</a> · <a href="codelab/en/run-openplc-on-qnx.md">Codelab</a> · <a href="#limitations">Limits</a> · <a href="#bahasa-melayu">Bahasa Melayu</a><br>
<a href="https://github.com/aimanmalib/openplc-qnx/actions/workflows/ci.yml"><img src="https://github.com/aimanmalib/openplc-qnx/actions/workflows/ci.yml/badge.svg" alt="CI: host tests, shellcheck, patches apply"></a> <img src="https://img.shields.io/badge/licence-GPL--3.0--only-12261F" alt="Licence: GPL-3.0-only"> <img src="https://img.shields.io/badge/QNX-8.0%20QSTI%20x86__64-E8A23A" alt="Target: QNX 8.0 QSTI x86_64"> <img src="https://img.shields.io/badge/upstream-v4.3.2-12261F" alt="Upstream tag v4.3.2"><br>
Built in Malaysia by <a href="https://aimanmalib.com">Aiman Malib</a> · <a href="https://sasateguh.com">Sasa Teguh</a> for the QNX Global Hackathon 2026</p>

I ported OpenPLC Runtime v4, an open-source PLC, to QNX 8.0. It builds on the target with QNX's own
clang, and a small resource manager shows the PLC's inputs and outputs as files under `/dev/openplc`.

**4 CPU hogs starved the web server. 0 of 5398 PLC scans ran late.** ([E15](#e15))

<p align="center"><img src="docs/img/tank-on-qnx.gif" width="720" alt="The tank demo page served by the QNX target: the PLC turns the pump on below 300 and off above 800 while the level moves"></p>

The animation is the tank demo running on the QNX target: a simulated tank, a PLC program that
switches the pump, and a web page that draws both.

- Video (135 s): [https://youtu.be/Y_NB6oy-rJg](https://youtu.be/Y_NB6oy-rJg)
- Codelab (English): [Run an open-source PLC on QNX 8.0 (no hardware needed)](codelab/en/run-openplc-on-qnx.md)
- Codelab (Bahasa Melayu): [Jalankan PLC sumber terbuka atas QNX 8.0 (tanpa perkakasan)](codelab/ms/run-openplc-on-qnx.md)
- One-hour codelab in C: [A safe-state output as a QNX resource manager](codelab/en/resmgr-safe-state.md) ([Bahasa Melayu](codelab/ms/resmgr-safe-state.md))
- Evidence for every claim: [`EVIDENCE.md`](EVIDENCE.md)
- Verify every number: `python3 scripts/verify-numbers.py` recounts each count in this README, the slides and the site from `results/` and fails if any differs
- Slides: [`docs/deck.pdf`](docs/deck.pdf) · pictures with captions: [`docs/gallery/`](docs/gallery/README.md)

This is an educational prototype, not for controlling real machinery.

## For judges

One row for each judging criterion and bonus prize. Every row links to the file that shows it and
to its rows in the [evidence index](#evidence-index); [`EVIDENCE.md`](EVIDENCE.md) maps each claim
to a line in a target log.

| Criterion | What I did | Where to look |
|---|---|---|
| Technological Implementation | The full runtime, not only the core: REST API, upload compiled on the target, Modbus, debug WebSocket, HTTPS, a service under `slm`. Nine guarded patches, each one from an error seen on the target, and 0011 so the EtherDOG leftover search works on QNX. | [`results/status-port.md`](results/status-port.md), [`patches/`](patches/), T3 21 of 21 in [`results/qnx/T3.md`](results/qnx/T3.md) · evidence [E2](#e2), [E3](#e3), [E4](#e4), [E5](#e5), [E10](#e10) |
| Design | One installer with `--dry-run`, one settings file, a tank page served by the target in the ISA-101 manner (alarm list with acknowledgement, level trend, watchdog state, a 3D view of the plant), and "what you should see" after each codelab step. | [Verify in 3 steps](#verify-in-3-steps), [3D view on the target](docs/img/tank-3d-1280.png), [gallery](docs/gallery/README.md), [slides](docs/deck.pdf), [Reproduce](#reproduce-install-and-run) · evidence [E6](#e6), [E7](#e7) |
| Potential Impact | A PLC lab with no hardware for QNX courses, such as the QNX Everywhere elective at UKM, in English and Malay. Every port patch has an upstream issue or pull request: openplc-runtime #298 to #306, aports #983 and #984. OpenPLC users keep the same Editor workflow. | [Who it is for](#who-it-is-for), [Upstream](#upstream), [Adopt](#adopt) · evidence [E6](#e6), [E7](#e7) |
| Innovation & AI Creativity | PLC inputs and outputs as files: a QNX resource manager serves `/dev/openplc`, so a shell script can be a sensor. Its channel has a fixed priority, so a busy client cannot lift it above the PLC threads. An advisor outside the PLC loop, run as a user that is not root, reads those files and explains the tank in English and Malay, by rules or through an optional language model; its write opens are refused and the PLC keeps running when it is killed. | [`/dev/openplc`](#qnx-native-io-devopenplc), [`qnx_resmgr_dev.c`](plugins/qnx_resmgr/qnx_resmgr_dev.c), [advisor](demo/advisor/README.md), [`results/qnx/advisor.log`](results/qnx/advisor.log) · evidence [E8](#e8) |
| Best Use of QNX-specific Technologies | Resource manager, fixed-priority channel, `slm` start at boot, four abilities with `on -u`, `ThreadCtl` runmask. | [Where QNX is used](#where-qnx-is-used), [`results/qnx/tanpa-root.log`](results/qnx/tanpa-root.log), [`results/qnx/serangan.md`](results/qnx/serangan.md) · evidence [E8](#e8), [E9](#e9), [E12](#e12), [E14](#e14), [E15](#e15) |
| Best Codelab | Two codelabs in English and Bahasa Melayu. The first, 12 steps, installs and runs the PLC; its English commands ran in order on a fresh image (T5). It is submitted to the official QNX codelabs repository as [qnx/codelabs#173](https://github.com/qnx/codelabs/pull/173). The second, one hour in C, builds a resource manager that only its owner may write and that forces its output off when the writes stop; every step ran on the target and was checked. | [English](codelab/en/run-openplc-on-qnx.md), [Bahasa Melayu](codelab/ms/run-openplc-on-qnx.md), [`results/qnx/T5.log`](results/qnx/T5.log), [safe-state codelab](codelab/en/resmgr-safe-state.md), [`results/qnx/codelab-safe.log`](results/qnx/codelab-safe.log) · evidence [E6](#e6), [E16](#e16) |

## Verify in 3 steps

You need a QNX 8.0 target. I used the QNX Software Center's QSTI for QEMU (x86_64), the image the
official QNX codelabs use. On the guest, open a root shell with `sudo -i` (as the codelab does), then:

1. Get the repository: `apk add git && git clone https://github.com/aimanmalib/openplc-qnx.git ~/openplc-qnx`
2. Install and start: `cd ~/openplc-qnx && sh port/qnx/install-qnx.sh && openplc-ctl start`
3. Load the tank and open its page: follow the codelab steps "Load the tank program" and "Watch the
   tank", then open port 8080 of the guest in a browser.

The installer builds everything on the guest; nothing is cross-compiled and no binary is downloaded
from me. Each claim in this file links to the log that shows it in [`EVIDENCE.md`](EVIDENCE.md).

## Status on QNX 8.0

From [`results/status-port.md`](results/status-port.md), which a script generates from the test results.

| Feature | State on the port |
|---|---|
| PLC core (`plc_main`) built on the target with QNX clang | enabled |
| REST API with JWT login | enabled |
| Program upload, compiled on the target | enabled |
| Run, stop, and start again from the program's initial state | enabled |
| Modbus TCP server and Modbus TCP master | enabled |
| Debug WebSocket (read, force and release variables) | enabled |
| HTTPS with a self-signed certificate | enabled |
| Service: start, stop, start at boot, restart after a crash | enabled |
| Heartbeat watchdog in its own process: safe outputs and a restart when the core stops scanning | enabled (ADR 0040) |
| `/dev/openplc` resource manager | enabled |
| CPU affinity for PLC task threads | ported, unused upstream |
| Runtime without root, four QNX abilities | enabled: the service runs as user 1100 under `slm` |
| Attacks by other local users: outputs, signals, the watchdog, memory, files, REST without login | refused: 34 of 34 (ADR 0041) |
| Retain variables kept in a file | enabled |
| OPC UA, S7comm, EtherCAT | disabled: outside this port's scope |

These are results of OpenPLC's own tests on my port:

- End-to-end (T3): 21 of 21 steps passed on the target.
- Upstream C++ host tests (T1): 6 of 6 test programs passed on the target.
- Upstream pytest suites (T2): 466 of 489 applicable tests passed on the target. Linux passes 468
  of the same 489 at the same upstream commit ([Linux T2](results/linux/T2.md)); the 2 that differ
  are explained in [`results/qnx/T2.md`](results/qnx/T2.md) (2 platform differences of the QSTI image).
  Each of the 23 failures has a written reason in `port/qnx/test-exceptions.json`.
- 30 minute run (T4): the tank program stayed `RUNNING`, with no watchdog fault.
- Fresh image (T5): the English codelab's commands, run in order on a fresh QSTI image, end with
  the tank running.
- Third-party programs: 8 of 11 OpenPLC programs from public, licensed repositories built with
  the Editor, compiled on the target and ran. The other 3 fail before the port: two in the Editor,
  one on a name clash in the Editor's generated code ([`results/qnx/compat.md`](results/qnx/compat.md)).

## Evidence index

Each row is a claim and the target logs that show it. Every log here starts with the target's
`uname -a` (`QNX qnxqemu 8.0.0 ... x86pc x86_64`), the upstream commit and this repository's commit.
[`EVIDENCE.md`](EVIDENCE.md) gives the line for each claim.

| | Claim | Logs |
|---|---|---|
| <a name="e1"></a>E1 | The target is QNX 8.0.0 on x86_64; QNX clang, Python and apk-tools are on the target | [g0-inventori.log](results/qnx/g0-inventori.log) |
| <a name="e2"></a>E2 | Upstream C++ host tests: 6 of 6 | [T1.md](results/qnx/T1.md) |
| <a name="e3"></a>E3 | Upstream pytest suites: 466 of 489 applicable (Linux: 468 of the same 489); the 2 that differ and every other failure have a written reason | [T2.md](results/qnx/T2.md), [`test-exceptions.json`](port/qnx/test-exceptions.json) |
| <a name="e4"></a>E4 | End-to-end: 21 of 21 steps; again 21 of 21 on the same PLC core after `kill -9` of the REST server; a REST stop and start on both cores without a watchdog trip, 9 of 9 | [T3.md](results/qnx/T3.md), [T3.log](results/qnx/T3.log), [T3-after-kill.md](results/qnx/T3-after-kill.md), [upload-selepas-kill.log](results/qnx/upload-selepas-kill.log) |
| <a name="e5"></a>E5 | 30 minute run: every status read `RUNNING`, no watchdog fault | [T4.log](results/qnx/T4.log) |
| <a name="e6"></a>E6 | The English codelab's commands, run in order on a fresh image, end with the tank running | [T5.log](results/qnx/T5.log) |
| <a name="e7"></a>E7 | The installer on a fresh image; `slm` restarts the server after `kill -9` and starts it after a reboot | [install-bersih.log](results/qnx/install-bersih.log) |
| <a name="e8"></a>E8 | `/dev/openplc`: files, values and errors; waiting for a change with `select()` and `ionotify()`; two clients at once; the tank runs through it | [resmgr-fungsi.log](results/qnx/resmgr-fungsi.log), [advisor-notify.log](results/qnx/advisor-notify.log), [resmgr-tekanan.log](results/qnx/resmgr-tekanan.log), [tangki-devfs.log](results/qnx/tangki-devfs.log) |
| <a name="e9"></a>E9 | The service runs as a non-root user with four abilities, and `slm` restarts it after `kill -9`; without any one ability, one feature fails | [tanpa-root.log](results/qnx/tanpa-root.log), [tanpa-root-kes.log](results/qnx/tanpa-root-kes.log) |
| <a name="e10"></a>E10 | Third-party OpenPLC programs: 8 of 11 build, compile on the target and run; each failure has its cause | [compat.md](results/qnx/compat.md), [compat.log](results/qnx/compat.log) |
| <a name="e11"></a>E11 | Heartbeat watchdog: a frozen PLC core gets safe outputs, a restart and `RUNNING` again; an operator's stop is not a fault; `slm` restarts the watchdog: 17 of 17 checks | [watchdog.log](results/qnx/watchdog.log) |
| <a name="e12"></a>E12 | 34 attacks as another user, as the advisor and as the service user with its abilities: all refused, and the PLC kept running on the same core with the watchdog armed; the run on the old build found two holes, now fixed | [serangan.md](results/qnx/serangan.md), [serangan.log](results/qnx/serangan.log), [serangan-sebelum.log](results/qnx/serangan-sebelum.log) |
| <a name="e13"></a>E13 | Lab checker: `openplc-ctl check tank` drives the inputs through `/dev/openplc` and passes 9 of 9 steps in English and Malay; a wrong expectation and a second writer both fail as they should: 14 of 14 checks | [check-tank.log](results/qnx/check-tank.log) |
| <a name="e14"></a>E14 | CPU hog: one busy process per CPU at a priority above the web server; the web server stops answering, the tank stays in its band, the scan count grows and the watchdog never trips; the first run found the `/dev/openplc` service below the hog, now at 20: 26 of 26 checks | [beban-cpu.log](results/qnx/beban-cpu.log) |
| <a name="e15"></a>E15 | Load with a kernel trace: the CPU hog plus a Modbus and REST flood from an ordinary user above it; the tank stays in its band, the watchdog never trips, and the kernel trace shows the scan task and its heartbeat pulses continuing after every hog was on a CPU, and the runtime counts 0 late scans of 5398 under the hogs: 38 of 38 checks, the REST server holding no epoll ([E17](#e17)) | [beban-trace.md](results/qnx/beban-trace.md), [beban-trace.log](results/qnx/beban-trace.log) |
| <a name="e16"></a>E16 | One-hour codelab in C: a resource manager refuses root's write (`EACCES`), forces its output off when its writer is killed and refuses `1` until a reset; 6 of 6 run steps checked on the target | [codelab-safe.log](results/qnx/codelab-safe.log) |
| <a name="e17"></a>E17 | The port's selector change: the runtime starts Python with poll as its default selector on QNX (ADR 0054); poll used from 8 threads at once, as the port starts the runtime, finished 9 of 9 runs; the load test checks the REST server holds no epoll, and a control shows the check sees one epoll and no poll; 6 of 6 load runs in a row passed 37 of 37 | [epoll-threads.log](results/qnx/epoll-threads.log), [beban-trace.md](results/qnx/beban-trace.md), [beban-trace-ulang.log](results/qnx/beban-trace-ulang.log) |

## Why QNX for a PLC

OpenPLC Runtime v4 was already written for a real-time scheduler. Its scan cycle thread runs with
`SCHED_FIFO` priority, its watchdog runs one level above, and its shared locks use priority
inheritance (`PTHREAD_PRIO_INHERIT`). On QNX these are basic properties of the microkernel:
fixed-priority preemptive scheduling, priority inheritance on mutexes, and message passing where a
server can run at its own priority instead of its client's.

A PLC also has to keep running when the parts around it fail. On QNX each driver and service is an
ordinary process, and that is how the port is built: when I kill the REST server with `kill -9`,
the PLC core keeps scanning and the service supervisor starts the server again. When the core
itself freezes, a separate watchdog process that it pulses once per scan holds the outputs safe,
kills the core, and the runtime starts it again. When I run one busy process per CPU at a priority
above the web server, the web server stops answering, yet the PLC keeps the tank in its band and the
watchdog never trips ([E14](#e14)); with an ordinary user flooding the Modbus and REST
ports above that load too, the kernel's own trace still shows the scan task running ([E15](#e15)). I show the mechanisms here, not their timing; this
project publishes no timing figures.

## What changed for QNX

Nine patches, each one from an error seen on the target, each one guarded so Linux builds are
unchanged. The first eight make the runtime build and run; the ninth keeps it answering after the web
server is killed. A tenth, 0011, is not needed to build or run: it lets the EtherDOG leftover search
find processes on QNX, which has `/proc/<pid>/exefile` instead of the `exe` link
([`results/qnx/exefile-check.log`](results/qnx/exefile-check.log), 7 of 7 checks on the target, ADR 0062).
`scripts/apply-patches.sh` applies them to the pinned upstream tag.

Each patch names its upstream report in an `Upstream:` line. Nine of them have their own issue on
Autonomy-Logic/openplc-runtime; 0002 and 0007 fix the same problems as Zen-cronic's open pull requests #293
and #288, so I confirmed those on my QNX target in a comment instead of opening a second report.

| Patch | File | Why | Upstream |
|---|---|---|---|
| 0001 build: skip `_FORTIFY_SOURCE` on QNX | `core/src/CMakeLists.txt` | QNX's fortified headers use a builtin clang does not provide | [#298](https://github.com/Autonomy-Logic/openplc-runtime/issues/298) |
| 0002 fix(utils): skip prctl timer slack on QNX | `core/src/plc_app/utils/utils.c` | `sys/prctl.h` is Linux only | [#293 (PR)](https://github.com/Autonomy-Logic/openplc-runtime/pull/293) |
| 0003 fix(retain): compare the blob length as size_t | `core/src/plc_app/plc_retain_file_store.cpp` | clang warning turned error | [#299](https://github.com/Autonomy-Logic/openplc-runtime/issues/299) |
| 0004 build: link libsocket and export runtime symbols | `core/src/CMakeLists.txt` | sockets live in `libsocket`; QNX clang ignores `-rdynamic` | [#300](https://github.com/Autonomy-Logic/openplc-runtime/issues/300) |
| 0005 fix(compile): read total memory with pidin | `scripts/compile.sh` | no `/proc/meminfo` on QNX | [#301](https://github.com/Autonomy-Logic/openplc-runtime/issues/301) |
| 0006 fix(compile): pass `-fno-gnu-unique` to GCC only | `scripts/Makefile.strucpp` | clang rejects the flag | [#302](https://github.com/Autonomy-Logic/openplc-runtime/issues/302) |
| 0007 fix(socket): give the transition worker a valid priority | `core/src/plc_app/unix_socket.c` | QNX refuses `SCHED_OTHER` priority 0 | [#288 (PR)](https://github.com/Autonomy-Logic/openplc-runtime/pull/288) |
| 0008 feat(core): pin PLC task threads with `ThreadCtl` | `core/src/plc_app/thread_affinity.h` | QNX branch next to the Linux one | [#303](https://github.com/Autonomy-Logic/openplc-runtime/issues/303) |
| 0009 fix(log): never block the runtime on a stalled log connection | `core/src/plc_app/utils/log.c` | after `kill -9` of the server, a full log socket blocked every thread that logs (ADR 0032) | [#304](https://github.com/Autonomy-Logic/openplc-runtime/issues/304) |
| 0011 fix(etherdog): find leftover EtherDOG processes through `exefile` | `webserver/etherdog_manager.py` | QNX procfs has no `/proc/<pid>/exe` link (ADR 0062) | [#306](https://github.com/Autonomy-Logic/openplc-runtime/issues/306) |

The first nine patches also apply to upstream v4.4.0. That release needs one more, kept apart in
`patches/v4.4.0/`: its `compile-clean.sh` calls `sync` with operands, and QNX `sync` takes none, so
every upload failed to compile ([#305](https://github.com/Autonomy-Logic/openplc-runtime/issues/305)). With it, T3 passes 21 of 21 on v4.4.0 too
([`results/qnx/T3-v4.4.0.md`](results/qnx/T3-v4.4.0.md)), and 21 of 21 on v4.4.1, released on 10 December, with all
eleven patches, 0011 included ([`results/qnx/T3-v4.4.1.md`](results/qnx/T3-v4.4.1.md); the first run, before 0011, in [`results/qnx/e2e-v4.4.1.log`](results/qnx/e2e-v4.4.1.log)).
`scripts/qnx-upstream-next.sh` builds a newer tag next to the pinned install, runs T3, then makes
v4.3.2 active again; CI checks that the series still applies to all three tags (ADR 0034).

Outside the patches: `port/qnx/psutil-qnx.patch` fixes the QNX psutil package the REST server
needs (`psutil-qnx-alpha3.patch` for the package qnx-ports/aports#951 moved to; the installer picks the
one that applies, [`results/qnx/psutil-pick.log`](results/qnx/psutil-pick.log), ADR 0052), and the installer writes the HTTPS certificate with a config file because the image's
`openssl` command crashes on `-addext`
([`results/qnx/openssl-addext.log`](results/qnx/openssl-addext.log), reported as
[qnx-ports/aports#985](https://github.com/qnx-ports/aports/issues/985)). The reasons are in `docs/decisions/` (ADR 0010 to 0017).

## QNX-native I/O: `/dev/openplc`

The `qnx_resmgr` plugin is a QNX resource manager inside the runtime. It serves the PLC's image
tables as files, so any program, even a shell script, can be a sensor or read an output:

```sh
cat /dev/openplc/status          # RUNNING
echo 1 > /dev/openplc/ix/0.3     # set the stop input (simulated)
cat /dev/openplc/qx/0.0          # pump output: 0
echo 450 > /dev/openplc/iw/0     # tank level
/opt/openplc-qnx/plugins/qnx_resmgr/tests/notify select /dev/openplc/qx/0.0 30  # waits for the pump to switch
```

```
 shell, plant.py ──open/read/write──▶ /dev/openplc ──▶ qnx_resmgr thread ──▶ shadow image
                                                     (fixed priority)          │
                                       PLC scan cycle ◀── copied each cycle ◀──┘
```

The plugin's channel uses a fixed priority, so a busy client cannot raise the service thread above
the PLC threads. Bad paths, values and writes to outputs are refused with `ENOENT`, `EINVAL` and
`EACCES`. A client can also wait for a value to change with `select()` or an `ionotify()` pulse,
instead of reading in a loop; the tank advisor waits this way for the pump and the alarm
(ADR 0043). The codelab's longest step walks through its `io_read` and `io_write` handlers.

## Where QNX is used

- `plugins/qnx_resmgr/qnx_resmgr_dev.c`: `resmgr_attach`, `io_read`, `io_write`, `io_notify` with
  `iofunc_notify_trigger` and an extended OCB, a channel with `_NTO_CHF_FIXED_PRIORITY`, a `SCHED_RR`
  service thread.
- `patches/0008-*.patch`: `ThreadCtl_r(_NTO_TCTL_RUNMASK, ...)` for CPU affinity.
- `scripts/qnx-nonroot.sh`: the runtime as a non-root user with `on -u` and four abilities (`priority`,
  `mem_lock`, `pathspace`, `network/privport`); each one left out loses one feature (ADR 0025). The
  service runs this way (ADR 0035).
- `port/qnx/openplc-ctl.sh`: service control with `on -d`, `on -A ... -u`, `ln -sP` and `slmctl`.
- `port/qnx/install-qnx.sh`: start at boot with a second System Launch and Monitor (`slm`) instance.
- `aports/extra/`: three `APKBUILD` recipes built natively on the target with `abuild`: `python3-pyserial`,
  `python3-pymodbus` and `openplc-runtime` (upstream v4.4.1 with the 11 patches; the installed package passed
  T3 21 of 21, [T3-apk.md](results/qnx/T3-apk.md)). `python3-dotenv` is now in `qnx-ports/aports` (#947), so I
  dropped my copy.
- `results/qnx/`: every target log starts with the target's `uname -a`.

## Who it is for

OpenPLC is the open-source PLC runtime that schools and small machine builders use. The upstream
repository has 492 stars and 115 forks. In OpenPLC the scan loop, the web UI, the Modbus server and
the plugins all run on one general-purpose OS. While porting it, I found that one stuck log reader
could stall the whole runtime. Patch 0009 fixes that.

QNX already runs controllers that must not stop, and it keeps each part in its own process. In this
port the web server and the advisor run as other users. They can read the PLC state. They cannot
write its outputs. I tested what that gives you on the QNX target:

- I ran 4 CPU hogs at priority 12, above the REST server (10) and below the PLC's `/dev/openplc`
  thread (20). The REST server stopped answering. The PLC's scan task was put on a CPU 3997 times,
  the watchdog never tripped, and the tank level stayed between 303 and 786, inside its 200 to 900
  limits. The runtime's own scan counter: 0 of 5398 scans finished late, after their next cycle was
  due ([E15](#e15)).
- I killed the REST server with `kill -9`. The PLC kept running and the end-to-end test still passed
  21 of 21 ([E4](#e4)).
- Other users tried 34 attacks on the PLC, including a user with the service's own abilities. QNX
  refused all 34 ([E12](#e12)).
- When the scan stops, a watchdog moves the outputs to a safe state. 17 of 17 checks pass ([E11](#e11)).

These counts are for my own code on an emulated CPU.

The first users I have in mind are students. On 11 June 2026 BlackBerry and Universiti Kebangsaan
Malaysia (UKM) announced that UKM is the first university in ASEAN to bring QNX Everywhere into its
curriculum, as an elective
([press release](https://qnx.software/en/press-release/2026/blackberry-and-ukm-partnership-to-advance-industry-5-0-in-malaysia-with-qnx-everywhere)).
A course like that needs a PLC to practise on. This one needs no lab hardware. The codelab goes from a
fresh QNX image to a running tank program in 12 steps, in English and Malay.


## Adopt

OpenPLC users keep their workflow: a program made in the OpenPLC Editor uploads over the same REST API
and is compiled on the QNX target, and any QNX program can read the PLC's I/O under `/dev/openplc`.

What adopting it takes today:

- **A course:** the codelab is the lab sheet. It ends with exercises (new pump thresholds, a low level
  alarm, your own sensor written in shell), and its commands are tested on a fresh image ([E6](#e6)).
  `openplc-ctl check tank` marks a student's program step by step, with steps and words from a lab file
  ([E13](#e13)).
- **An OpenPLC user:** the [Reproduce](#reproduce-install-and-run) steps, then upload from the Editor to
  `https://<guest>:8443`. Nothing in the user's program changes.
- **Packages:** `python3-dotenv` is already in [qnx-ports/aports](https://github.com/qnx-ports/aports)
  (#947). The `pyserial` and `pymodbus` recipes in [`aports/`](aports/README.md) built on the target with
  `abuild`, and both are open pull requests to `qnx-ports/aports` (see [Upstream](#upstream)). The
  `openplc-runtime` recipe packages the runtime itself (ADR 0058).

## Reproduce: install and run

From a fresh QSTI image to the tank page. These are the steps T5 runs on a fresh image ([E6](#e6));
the [codelab](codelab/en/run-openplc-on-qnx.md) has every command and "what you should see".

| | |
|---|---|
| Target | QSTI for QEMU, x86_64 (`QNX qnxqemu 8.0.0 ... x86pc x86_64`) |
| QNX tools | QNX SDP 8.0 through the QNX Software Center, package `com.qnx.qnx800.quickstart.qemu` |
| Compiler | QNX clang 22.1.8 on the target (no cross-compile) |
| Runtime | Python 3.14.0, apk-tools 3.0.6 from the image's package repository |

1. On your computer, install the QSTI package above through the QNX Software Center and start it in
   QEMU with network access, as the official codelab for
   [Ubuntu](https://qnx.github.io/codelabs/setup-qsti-qemu-on-ubuntu/) or
   [WSL](https://qnx.github.io/codelabs/qsti-qemu-on-wsl/) shows.
2. Log in over SSH as `qnxuser` and open a root shell with `sudo -i`.
3. `apk add git && git clone https://github.com/aimanmalib/openplc-qnx.git ~/openplc-qnx`
4. `cd ~/openplc-qnx && sh port/qnx/install-qnx.sh --dry-run` prints the steps; run it again without
   `--dry-run` to build the runtime on the guest. Each step prints one `==>` line.
5. `openplc-ctl start`, then `openplc-ctl status` reports `started` and
   `curl -sk https://127.0.0.1:8443/api/version` answers.
6. Codelab step "Load the tank program" (curl, no Editor needed): `/api/status` reports `RUNNING`.
7. Codelab step "Watch the tank": start `demo/tank/plant.py` and `demo/tank/web.py`, then open
   port 8080 of the guest. The pump starts below 300 and stops above 800.

All settings are in one file, `port/qnx/openplc-qnx.conf`: paths, packages, compiler, plugins and
ports. The installer is idempotent: run it again and each step reports that its result is already there.

## Tests

- `python3 -m unittest discover -s tests/unit -t .` runs the host unit tests.
- `python3 scripts/compat.py build` then `scripts/qnx-compat.sh` runs the third-party programs in `tests/compat/programs.json` on the target.
- `scripts/run-tests-qnx.sh` runs upstream's T1 and T2 suites on the target and writes `results/qnx/T1.md` and `T2.md`.
- `scripts/qnx-t3.sh` runs the end-to-end test; `scripts/qnx-t4.sh` the 30 minute run; `scripts/qnx-t5.sh` the codelab on a fresh image.

## Other OpenPLC work on QNX

Two other people ported OpenPLC to QNX 8.0 in the same week, and Zen-cronic sent the first QNX
changes upstream. Each cell for their work comes from their own README or pull request.

| | [Zen-cronic](https://github.com/Autonomy-Logic/openplc-runtime/pull/288) | [tsang326/openplc-qnx](https://github.com/tsang326/openplc-qnx) | This entry |
|---|---|---|---|
| Started | 3 December (issue #287, PR #288) | 4 December (first commit) | 29 November (commit `242e291`) |
| OpenPLC version | v4.4.0 (`4bae930`) and `development` | v4.4.0 | v4.3.2 (`9fb5e1a`) pinned; T3 also on v4.4.0 (`4bae930`) and v4.4.1 (`fe0ccce`) |
| CPU | x86_64 and aarch64le built, x86_64 run | aarch64le | x86_64 |
| Built where | on a Linux host with `qcc` | on a Linux host with `qcc` | on the QNX target with its own clang |
| I/O | a test plugin that reads files (not in the PR) | a native Modbus TCP plugin | `/dev/openplc` resource manager, Modbus TCP, REST, debug WebSocket |
| Web server and Editor upload | not included | not included; programs built on a host | included; uploads compiled on the target |
| Tests on QNX | upstream's host tests, 26 of 26 programs (#293) | 12 published programs, 7 run unchanged | upstream's suites: T3 21 of 21, C++ 6 of 6, pytest 466 of 489 (Linux 468) |
| Delivered as | upstream PRs [#288](https://github.com/Autonomy-Logic/openplc-runtime/pull/288), [#293](https://github.com/Autonomy-Logic/openplc-runtime/pull/293); issues [#286](https://github.com/Autonomy-Logic/openplc-runtime/issues/286), [#287](https://github.com/Autonomy-Logic/openplc-runtime/issues/287); [qnx-ports/build-files#357](https://github.com/qnx-ports/build-files/pull/357) | its own repository, GPL-3.0 | this repository; upstream issues [openplc-runtime#298–#306](https://github.com/Autonomy-Logic/openplc-runtime/issues/298), one per patch; open PRs [aports#983](https://github.com/qnx-ports/aports/pull/983), [#984](https://github.com/qnx-ports/aports/pull/984), [psutil#2](https://github.com/qnx-ports/psutil/pull/2) |

Patches 0002 and 0007 here fix the same two problems as Zen-cronic's `prctl` guard and #288. They came
from errors on my target on 1 December (commit `fb6f5c6`).

**What this entry adds.** The whole runtime is built on the QNX target with QNX's own clang, not
cross-built, including the web server and program upload from the OpenPLC Editor. A resource manager
serves the PLC's I/O as files under `/dev/openplc`. `slm` starts the runtime at boot and restarts the
web server after a `kill -9`. OpenPLC's own T1, T2 and T3 suites run on the target, and a codelab in
English and Bahasa Melayu takes a student from a fresh image to a running tank.

Upstream is pinned at `v4.3.2`, the last tag before v4.4.0 added a licensing module with a hardware ID
reader ([136 commits](https://github.com/Autonomy-Logic/openplc-runtime/compare/v4.3.2...v4.4.0)). The
same patches plus one run on v4.4.0 and v4.4.1 as well: T3 21 of 21 on each (`results/qnx/T3-v4.4.0.md`,
`results/qnx/T3-v4.4.1.md`).

## Upstream

Each patch names its upstream issue or pull request: openplc-runtime #298 to #306, and qnx-ports/aports
#983 and #984 for two Python packages the Modbus plugin needs. When a release includes a fix, the matching
patch is deleted here.

Upstream: [Autonomy-Logic/openplc-runtime](https://github.com/Autonomy-Logic/openplc-runtime) at tag
`v4.3.2` (commit `9fb5e1a`), pinned in `UPSTREAM`. Tested on v4.3.2, v4.4.0 and v4.4.1 (`patches/v4.4.0.upstream`, `patches/v4.4.1.upstream`).
This repository holds patches and scripts only.

What I sent upstream from this work, and where each one stands (state from `gh pr view` and `gh issue view`, 15 December):

| Upstream | What it adds | From here | State |
|---|---|---|---|
| [openplc-runtime #298–#306](https://github.com/Autonomy-Logic/openplc-runtime/issues?q=is%3Aissue+author%3Aaimanmalib) (issues) | one issue per port patch: 0001, 0003–0006, 0008–0011, each with its diff | [`patches/`](patches) | open. On 14 December an OpenPLC contributor replied on all nine: "it's now in our pipeline." |
| comments on [openplc-runtime#288](https://github.com/Autonomy-Logic/openplc-runtime/pull/288#issuecomment-7645385093) and [#293](https://github.com/Autonomy-Logic/openplc-runtime/pull/293#issuecomment-7645385687) | patches 0007 and 0002 confirmed on a second QNX 8.0 target | [`patches/`](patches) | posted |
| [qnx-ports/aports#983](https://github.com/qnx-ports/aports/pull/983) | `extra/python3-pyserial`, with a QNX `list_ports` patch | [`aports/extra/python3-pyserial`](aports/extra/python3-pyserial) | approved on 14 December by a qnx-ports reviewer who tested it on a Raspberry Pi 5; not merged yet |
| [qnx-ports/aports#984](https://github.com/qnx-ports/aports/pull/984) | `extra/python3-pymodbus` 3.16.3 | [`aports/extra/python3-pymodbus`](aports/extra/python3-pymodbus) | updated on 15 December with the reviewer's two changes; in review; [suite on QNX](results/qnx/apk-python3-pymodbus-suite.log): 2043 passed, 0 failed |
| [qnx-ports/psutil#2](https://github.com/qnx-ports/psutil/pull/2) | fixes `ppid`, `cpu_times`, `create_time` and `process_iter` on QNX 8.0 | [`docs/upstream/psutil/`](docs/upstream/psutil) | open, no reply yet |
| [qnx/qnx-agent-skills#6](https://github.com/qnx/qnx-agent-skills/pull/6) | skill `qnx-resmgr-file-per-point`: a resource manager with one file per I/O point | [`docs/upstream/qnx-agent-skills-lesson.md`](docs/upstream/qnx-agent-skills-lesson.md) | open, no reply yet |
| [qnx-ports/aports#985](https://github.com/qnx-ports/aports/issues/985) (issue) | `openssl req -addext` crashes with a segmentation fault; the config-file form works | [`results/qnx/openssl-addext.log`](results/qnx/openssl-addext.log) | open, no reply yet |

`python3-dotenv` needed no pull request: [qnx-ports/aports#947](https://github.com/qnx-ports/aports/pull/947)
landed first.

## Limitations

- Tested only on the QSTI for QEMU, x86_64. No other board or architecture is claimed.
- OPC UA, S7comm and EtherCAT are off.
- No comparison with other operating systems and no numbers about QNX itself.
- The public CI runs host checks only (unit tests, shellcheck, patches apply). QNX software cannot run on public CI under its licence, so the target tests run on my laptop.
- The QNX licence used is non-commercial.
- Without root, `on` stays as a root parent that only waits for the server. The service user owns the install
  directory and `core/` (not their files), because an upload recreates `core/generated` (ADR 0035).
- Under my first load test the REST server died with signal 11 (ADR 0050). Werkzeug opens a selector
  per request, so I changed the port: on QNX the runtime starts Python with poll as its default
  selector, and the load test checks the REST server holds no epoll ([E17](#e17), ADR 0054). Code
  that asks for epoll by name is outside this change.
- Educational prototype, not for controlling real machinery.
- Security scope, known limits and how to report a problem: [docs/SECURITY.md](docs/SECURITY.md).

## Licence and credits

- Code: GPL-3.0-only ([LICENSE](LICENSE)). Codelab text: also CC BY 4.0. Details in [NOTICE.md](NOTICE.md).
- OpenPLC is a project of Autonomy Logic. This port is not affiliated with or endorsed by Autonomy Logic.
- QNX is a trademark of BlackBerry Limited. This port is not affiliated with or endorsed by BlackBerry.
- Built for the QNX Global Hackathon 2026, category Open-Source Contribution & Ports.

## Bahasa Melayu

Projek ini memindahkan OpenPLC Runtime v4, PLC sumber terbuka, ke QNX 8.0. Teras PLC dan program
pengguna dikompil terus di sasaran QNX. Codelab Bahasa Melayu:
[Jalankan PLC sumber terbuka atas QNX 8.0 (tanpa perkakasan)](codelab/ms/run-openplc-on-qnx.md).
Prototaip pendidikan, bukan untuk mengawal mesin sebenar.
