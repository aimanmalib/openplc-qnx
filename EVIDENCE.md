# Evidence

Each claim in the README, and the file and line that show it. Every file under `results/qnx/` is
written by a script in `scripts/` and starts with the target's `uname -a`, the upstream commit, this
repository's commit and the UTC time. None is edited by hand.

Educational prototype, not for controlling real machinery. These are results of OpenPLC's tests and
of this port's own scripts on my target; they are not an evaluation of QNX.

## The target

| Claim | Where |
|---|---|
| The target is QNX 8.0.0 on x86_64 (QSTI for QEMU) | `results/qnx/g0-inventori.log:1` |
| The compiler on the target is QNX clang 22.1.8 | `results/qnx/g0-inventori.log:17` |
| Python 3.14.0 and apk-tools 3.0.6 come from the image | `results/qnx/g0-inventori.log:37`, `:52` |

## The port

| Claim | Where |
|---|---|
| `plc_main` is built on the target and the REST server answers | `results/qnx/g1-teras.log:30` (`PING:OK`) |
| The tank program is compiled on the target and runs | `results/qnx/g1-running.log:31` (`SUCCESS`), `:33` (`RUNNING`) |
| End-to-end test: 21 of 21 steps passed | `results/qnx/T3.md:10` |
| Upstream C++ host tests: 6 of 6 passed | `results/qnx/T1.md:20` |
| Upstream pytest suites: 466 of 489 applicable passed | `results/qnx/T2.md:25` |
| Every failure has a written reason | `port/qnx/test-exceptions.json` |
| Feature list (enabled, disabled and why) | `results/status-port.md` |
| The patch series applies to the pinned tag | `scripts/apply-patches.sh`, run by every commit check |
| Why each patch exists | `docs/decisions/0010-upstream-patches-for-qnx.md` |

## Service and recovery

| Claim | Where |
|---|---|
| The installer works on a fresh image | `results/qnx/install-bersih.log:6` to `:211` |
| `kill -9` of the server: the supervisor starts it again | `results/qnx/install-bersih.log:224` |
| The runtime comes back after a guest reboot with no start command | `results/qnx/install-bersih.log:234` |
| The PLC core keeps running while the REST server is killed | `results/qnx/tangki-devfs.log:24` |
| After that kill, upload and T3 work on the same PLC core: 21 of 21 (patch 0009, ADR 0032) | `results/qnx/T3-after-kill.log:8`, `results/qnx/T3-after-kill.md:10` |
| A REST stop reaches `STOPPED` with the Modbus plugin on, before and after that kill; the scan watchdog does not trip (ADR 0046); 9 of 9 checks | `results/qnx/upload-selepas-kill.log:14`, `:23`, `:25`, `:28` |
| The same patches plus `patches/v4.4.0/` on upstream v4.4.0: T3 21 of 21 (ADR 0034) | `results/qnx/T3-v4.4.0.log:2`, `results/qnx/T3-v4.4.0.md:10` |
| The same patches plus `patches/v4.4.0/` on upstream v4.4.1: T3 21 of 21 (ADR 0034) | `results/qnx/T3-v4.4.1.log:2`, `results/qnx/T3-v4.4.1.md:10`, `results/qnx/e2e-v4.4.1.log:2` |
| The psutil QNX fix | `results/qnx/install-psutil-fix.log:34` |
| Heartbeat watchdog (ADR 0040): `slm` runs openplc-wd; it is armed on the running plc_main | `results/qnx/watchdog.log:24`, `:25` |
| A frozen core (`kill -STOP`): trip, outputs safe, the plant sees the pump off, plc_main stopped with `SIGKILL` | `results/qnx/watchdog.log:27`, `:29`, `:30` |
| The runtime manager starts a new plc_main, `RUNNING` again, the watchdog armed on the new core, the pump follows the PLC | `results/qnx/watchdog.log:31`, `:32`, `:33`, `:34` |
| An operator's stop is not a fault: watchdog idle, no trip while the PLC is stopped, armed again after start | `results/qnx/watchdog.log:38`, `:39`, `:41` |
| `slm` restarts the watchdog itself (it started a new openplc-wd); the running core registered again; the PLC stayed `RUNNING`; 17 of 17 checks | `results/qnx/watchdog.log:44`, `:45`, `:49` |

## `/dev/openplc`

| Claim | Where |
|---|---|
| Files, values and errors (`ENOENT`, `EINVAL`, `EACCES`) | `results/qnx/resmgr-fungsi.log:97` |
| Waiting for a change (`io_notify`): `select()` wakes on a client write, `ionotify()` pulse wakes when the scan switches the pump, 11 of 11 cases | `results/qnx/resmgr-fungsi.log:104`, `:111`, `:115` |
| The advisor waits with `select()` on pump and alarm; a look started by a real pump switch | `results/qnx/advisor-notify.log:44`, `:31` |
| The service channel's `_NTO_CHF_FIXED_PRIORITY`: a client at 30 or 12 leaves the service thread at its own 20; without the flag the thread takes the client's priority, 8 of 8 checks | `results/qnx/fixed-priority.log:23`, `:25` |
| Stops cleanly while clients hold files open; two processes at once | `results/qnx/resmgr-tekanan.log:36` |
| The tank runs on the target through `/dev/openplc` | `results/qnx/tangki-devfs.log:72` |
| The same tank through Modbus master | `results/qnx/tank-modbus.log:44` |

## Longer runs and the codelab

| Claim | Where |
|---|---|
| 30 minute run: every status read `RUNNING` | `results/qnx/T4.log:94` |
| 30 minute run: no watchdog fault in the runtime log | `results/qnx/T4.log:105` |
| The English codelab's commands pass on a fresh image | `results/qnx/T5.log:460`, `:470` |
| The one-hour codelab: only the owner may write (root refused, `EACCES`), the output goes to its safe state after its writer is killed and stays there until a reset; 6 of 6 run steps checked on the target | `results/qnx/codelab-safe.log:44`, `:45`, `:48` |
| Lab checker (ADR 0044): `openplc-ctl check tank` drives the inputs through `/dev/openplc`, 9 of 9 steps pass in English and in Malay | `results/qnx/check-tank.log:183`, `:184`, `:201` |
| The checker does not pass what it is given: a step with a wrong expectation is not passed and shows want and got; the plant simulator writing the level is named, then the check passes once it stops; 14 of 14 checks | `results/qnx/check-tank.log:206`, `:216`, `:231`, `:233` |
| CPU hog (ADR 0045): one busy process per CPU running at priority 12, above the web server; the web server gives no answer, the tank level stayed in its band, the scan count grows | `results/qnx/beban-cpu.log:31`, `:33`, `:35`, `:38` |
| Under the hog the watchdog stays armed with no trip; the web server answers again after it; 26 of 26 checks | `results/qnx/beban-cpu.log:40`, `:42`, `:54` |
| The `/dev/openplc` service thread runs at its fixed priority 20, above the hog (it starved at 10) | `results/qnx/beban-cpu.log:21` |
| Load test (ADR 0050): the CPU hog plus a Modbus and REST flood from uid 1000 at priority 13; the tank level stayed in its band and the watchdog stayed armed with no trip | `results/qnx/beban-trace.log:38`, `:43`, `:61` |
| The REST server ran through the whole run with the same pid, and slm logged no component terminated by a signal | `results/qnx/beban-trace.log:53`, `:57` |
| The port starts the runtime with poll as Python's default selector on QNX, and the REST server holds no epoll instance under the load (ADR 0054); poll used from 8 threads at once finished 9 of 9 runs, none blocked; control: one epoll counts in pidin, poll counts 0; 6 of 6 load runs in a row 37 of 37 with the check | `results/qnx/beban-trace.log:58`, `results/qnx/beban-trace-ulang.log:14`, `results/qnx/epoll-threads.log:16`, `:17`, `:18`, `:21`, `:22` |
| The kernel trace (tracelogger, read by `scripts/kev_count.py`) shows the scan task TASK0 put on a CPU after every hog was on a CPU, and heartbeat pulses from plc_main to openplc-wd; 38 of 38 checks | `results/qnx/beban-trace.log:68`, `:72`, `:77` |
| Form text (ADR 0055): 4 CPU hogs at priority 12, above the REST server (10), below the `/dev/openplc` thread (20); the scan task TASK0 was put on a CPU 3997 times; the tank level stayed in 200..900 (303..786) under the hog | `results/qnx/beban-trace.log:24`, `:34`, `:38`, `:66` |
| Late scans (L3, ADR 0050), from the runtime's own scan counter read over REST before and after each stretch: late scans: 0 of 1624 before the hog, 0 of 5398 under the hog (a late scan ended after its next cycle was due); the load test fails when either count is missing | `results/qnx/beban-trace.log:32`, `:47`, `:56` |
| Third-party OpenPLC programs: 8 of 11 compiled and ran on the target | `results/qnx/compat.log:82`, `results/qnx/compat.md:15` |
| The README animation was recorded from the target | `results/qnx/tank-gif.log:30` |
| OpenPLC Editor 4.3.5 builds the tank program, uploads it to the runtime on the QNX target and shows live values: every step passed, 50 s clip; the work folder is outside HOME and every recorded frame's screen text is checked for host paths (ADR 0036) | `results/qnx/editor-clip.log:1`, `:25`, `:28` |

## Other QNX work

| Claim | Where |
|---|---|
| CPU affinity with `ThreadCtl` | `results/qnx/affinity.log:25` |
| Runtime without root: no root process, `RUNNING`, `/dev/openplc` and Modbus with four abilities | `results/qnx/tanpa-root-kes.log:35`, `:38`, `:42` |
| The service itself without root: started by `slm` as user 1100, no root process, `/dev/openplc` and Modbus up, no refused privilege, back as user 1100 after `kill -9` (ADR 0035) | `results/qnx/tanpa-root.log:16`, `:17`, `:18`, `:19`, `:25`, `:29` |
| Attack matrix (ADR 0041): another user, the advisor's user and the service user with its abilities; 34 of 34 attacks refused | `results/qnx/serangan.log:78`, `results/qnx/serangan.md:12` |
| Refused: take over and disarm the watchdog (`EPERM`), read the user database (`EACCES`) | `results/qnx/serangan.log:35`, `:36`, `:41` |
| After the attacks: `RUNNING`, the same plc_main, the watchdog armed on it, no trip, the database directory closed | `results/qnx/serangan.log:69`, `:70`, `:73`, `:74`, `:75` |
| The same attacks on the build before the fix: the watchdog taken over and disarmed, the database read, the watchdog no longer armed; 30 of 34 refused | `results/qnx/serangan-sebelum.log:27`, `:28`, `:33`, `:65`, `:70` |
| Tank advisor outside the PLC loop: runs as a user that is not root, both write opens refused (`EACCES`), the model mode answered in English and Malay, the PLC keeps scanning while the advisor is stopped and killed (ADR 0031) | `results/qnx/advisor.log:37`, `:46`, `:59`, `:75`, `:77` |
| Rerun against the service as user 1100: the advisor (rule mode) still runs as uid 1101, both write opens refused (`EACCES`), the PLC keeps scanning while the advisor is killed; the compatibility matrix is unchanged at 8 of 11 | `results/qnx/advisor-nonroot.log:37`, `:46`, `:47`, `:68`, `results/qnx/compat.log:82` |
| The tank page shows the advisor: while it runs as user 1101 the page API carries its sentence in English and Malay, its write opens are refused on camera (`EACCES`), and after `kill -9` of the advisor the page reads "advisor not running" while the PLC stays `RUNNING`; its trend never contradicts the pump and the panel shows the age of each look (ADR 0037, ADR 0038) | `results/qnx/video-takes.log:37`, `:39`, `:42`, `:44` |
| `APKBUILD` recipes built with `abuild` on the target (two kept; `python3-dotenv` is now upstream, qnx-ports/aports#947) | `results/qnx/apk-python3-pymodbus.log:39`, `apk-python3-pymodbus-suite.log`, `apk-python3-pyserial.log`, `apk-python3-dotenv.log` |
| The installer's psutil fix fits both QNX packages: the image's (tag `qnx-release-7.2.2-r1`) gets `psutil-qnx.patch`, the one qnx-ports/aports#951 builds from (tag `qnx-7.2.2_alpha3`) gets `psutil-qnx-alpha3.patch`; both patched copies pass the same 8 of 10 probe checks, the other 2 need the C part of qnx-ports/psutil#2 (ADR 0052) | `results/qnx/psutil-pick.log` |
| Upstream psutil (qnx-ports/psutil, branch `qnx-7.2.2` head) built on the target: 6 of 10 Process checks fail (`ppid`, `cpu_times`, `create_time` units, exited processes reported as `AccessDenied`); with `docs/upstream/psutil/0001-*.patch` all 10 pass | `results/qnx/psutil-upstream-sebelum.log:27`, `results/qnx/psutil-upstream-selepas.log:27` |
