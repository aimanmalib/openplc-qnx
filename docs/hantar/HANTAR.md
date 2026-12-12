# Submission text: OpenPLC Runtime on QNX 8.0

## How to use this file

This is the text for the QNX Global Hackathon form, one section per form field. Copy each field as it is. The
description is the part between the two comment markers in "About the project". Every number in it comes from a log
under `results/` and is listed in `EVIDENCE.md`. Run `python3 ~/hackathon/semak_hantar.py 2026-qnx-global-hackathon`
after any edit. Every form field with its limit, step by step, is in [`BORANG.md`](BORANG.md).

## Project name

OpenPLC Runtime on QNX 8.0

## Tagline

OpenPLC ported to QNX 8.0. PLC inputs and outputs are files under /dev/openplc, and the PLC keeps scanning when its web server is killed.

## Category

Open-Source Contribution & Ports. Bonus prizes this entry fits: Best Codelab / Tutorial, Best use of QNX-specific
Technologies.

## Links

- Repository: https://github.com/aimanmalib/openplc-qnx
- Upstream project (referenced by URL, not forked): https://github.com/Autonomy-Logic/openplc-runtime
- Upstream pull request: https://github.com/qnx-ports/aports/pull/983 (pyserial). Also open:
  https://github.com/qnx-ports/aports/pull/984 (pymodbus), https://github.com/qnx-ports/psutil/pull/2 (psutil),
  https://github.com/qnx/qnx-agent-skills/pull/6 (resource manager skill). Issue: https://github.com/qnx-ports/aports/issues/985
- Upstream issues, one per port patch: https://github.com/Autonomy-Logic/openplc-runtime/issues/298 to /305
- Codelab (English): https://aimanmalib.github.io/openplc-qnx/codelab/en/ (live when the repository opens; the
  same codelab is `codelab/en/run-openplc-on-qnx.md` in the repository)
- Codelab (Bahasa Melayu): https://aimanmalib.github.io/openplc-qnx/codelab/ms/ (live when the repository opens;
  `codelab/ms/run-openplc-on-qnx.md`)
- One-hour codelab in C (English and Bahasa Melayu): https://aimanmalib.github.io/openplc-qnx/codelab/en/resmgr-safe-state/
  (live when the repository opens; `codelab/en/resmgr-safe-state.md`, `codelab/ms/resmgr-safe-state.md`)
- Video (150 s, YouTube): https://youtu.be/apQ8tsXQMLM

## About the project

<!-- huraian mula -->
## Who it is for

OpenPLC is the open-source PLC runtime that schools and small machine builders use. The upstream repository has 492
stars and 115 forks. In OpenPLC the scan loop, the web UI, the Modbus server and the plugins all run on one
general-purpose OS. While porting it, I found that one stuck log reader could stall the whole runtime. Patch 0009
fixes that.

QNX already runs controllers that must not stop, and it keeps each part in its own process. In this port the web
server and the advisor run as other users. They can read the PLC state. They cannot write its outputs. I tested what
that gives you on the QNX target:

- I killed the REST server with kill -9. The PLC kept running and the end-to-end test still passed 21 of 21.
- Other users tried 34 attacks on the PLC, including a user with the service's own abilities. QNX refused all 34.
- When the scan stops, a watchdog moves the outputs to a safe state. 17 of 17 checks pass.

The first users I have in mind are students. In June 2026 BlackBerry and UKM announced that UKM is the first
university in ASEAN to bring QNX Everywhere into its curriculum, as an elective
([press release](https://qnx.software/en/press-release/2026/blackberry-and-ukm-partnership-to-advance-industry-5-0-in-malaysia-with-qnx-everywhere)).
A course like that needs a PLC to practise on. This one needs no lab hardware. The codelab goes from a fresh QNX
image to a running tank program in 12 steps, in English and Malay.

## What it does

OpenPLC Runtime v4, an open-source IEC 61131-3 PLC, now builds and runs on QNX 8.0. A program made in the OpenPLC
Editor is uploaded over the REST API and compiled on the target with QNX's own clang. The scan cycle, web server,
Modbus TCP and debug WebSocket run on QNX.

My plugin `qnx_resmgr` is a QNX resource manager that serves the PLC's inputs and outputs as files under
`/dev/openplc`. `echo 450 > /dev/openplc/iw/0` sets the tank level; writes to outputs fail with `EACCES`. An advisor
process reads those files and explains the tank in English and Malay.

## How I built it

I used the QNX Quick Start Target Image (QSTI) for QEMU from QNX SDP 8.0. Upstream is pinned at
v4.3.2, because v4.4.0 adds a licensing module with a hardware ID. The port is 9 small patches. Each one comes from an
error I saw on the target and is guarded, so Linux builds do not change.

## Other OpenPLC work on QNX

Two other people ported OpenPLC to QNX 8.0 in the same week, and I credit both. Zen-cronic cross-built the v4.4.0
core and sent the first QNX changes upstream (openplc-runtime #286, #287, #288, #293 and qnx-ports/build-files#357).
tsang326 cross-built v4.4.0 for aarch64 with a Modbus TCP plugin and ran 12 published programs, 7 unchanged.

What this entry adds: the whole runtime built on the target, PLC I/O as files, `slm` restart, and upstream's suites run on QNX.

## Evidence of QNX use

`plugins/qnx_resmgr/qnx_resmgr_dev.c` (resource manager), `patches/0008-*.patch` (`ThreadCtl`),
`port/qnx/openplc-ctl.sh` (`slm`) and `scripts/qnx-nonroot.sh` (`on -u`). Every log in `results/qnx/` starts with the
target's `uname -a`.

## Tested on the target

OpenPLC's own suites ran on QNX: end-to-end 21 of 21, C++ 6 of 6, pytest 466 of 489 applicable; 21 of the 23
failures also fail on upstream Linux. 8 of 11 OpenPLC programs from other people's repositories compiled and ran.

## Upstream

Each patch now has an upstream issue or pull request, and its header names it.

- Autonomy-Logic/openplc-runtime: issues #298 to #305 report the problems nobody had filed yet. Zen-cronic opened
  fixes for two of the same problems during the hackathon (#288 and #293). I link to those instead of filing
  duplicates.
- qnx-ports/aports: pull requests #983 (python3-pyserial) and #984 (python3-pymodbus). The runtime's Modbus plugin
  needs both, and neither package was there for QNX.
- Also open: qnx-ports/psutil#2, qnx/qnx-agent-skills#6 and issue qnx-ports/aports#985.

When a release includes a fix, the matching patch is deleted here.

## Challenges I ran into

QSTI refuses root SSH logins and has no OpenRC, so everything runs as `qnxuser` with `sudo` under `slm`. The image's
psutil broke the REST server's process checks, and QNX refuses `SCHED_OTHER` at priority 0.

## What I learned

A resource manager is a short path from a PLC's memory to every other program on the system.

## What's next

I want the open pull requests merged. After that, a board that QNX supports, with real
inputs and outputs.

## Limitations

- Tested only on the QSTI for QEMU, x86_64. No other board or architecture is claimed.
- No timing numbers: the QNX non-commercial licence doesn't allow publishing benchmark results.
- OPC UA, S7comm and EtherCAT are off.
- Educational prototype, not for controlling real machinery.

## How it meets the judging criteria

**Technological Implementation.** A real port, built on the target, checked by upstream's own test suites on QNX.

**Design.** One installer, one settings file, and a tank page that shows the PLC's state.

**Potential Impact.** A PLC lab with no hardware for QNX courses like UKM's, in English and Malay, and an upstream
issue or pull request for every port patch.

**Innovation.** PLC I/O as files under `/dev/openplc` on a fixed-priority channel (`_NTO_CHF_FIXED_PRIORITY`), `slm`
start and restart, a service without root under `on -u` with four abilities, and `ThreadCtl` run masks for PLC threads.
<!-- huraian akhir -->

## Built with

qnx, qnx-sdp-8.0, qemu, c, c++, python, openplc, modbus

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- Submit: I press it myself, close to the deadline.
