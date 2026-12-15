# Submission text: OpenPLC Runtime on QNX 8.0

## How to use this file

This is the text for the QNX Global Hackathon form, one section per form field. Copy each field as it is. The
description is the part between the two comment markers in "About the project". Every number in it comes from a log
under `results/` and is listed in `EVIDENCE.md`. Run `python3 scripts/verify-numbers.py`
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
- Upstream issues, one per port patch: https://github.com/Autonomy-Logic/openplc-runtime/issues/298 to /306
- Codelab (English): https://aimanmalib.github.io/openplc-qnx/codelab/en/ (live when the repository opens; the
  same codelab is `codelab/en/run-openplc-on-qnx.md` in the repository)
- Codelab (Bahasa Melayu): https://aimanmalib.github.io/openplc-qnx/codelab/ms/ (live when the repository opens;
  `codelab/ms/run-openplc-on-qnx.md`)
- One-hour codelab in C (English and Bahasa Melayu): https://aimanmalib.github.io/openplc-qnx/codelab/en/resmgr-safe-state/
  (live when the repository opens; `codelab/en/resmgr-safe-state.md`, `codelab/ms/resmgr-safe-state.md`)
- Video (135 s, YouTube): https://youtu.be/Y_NB6oy-rJg

## About the project

<!-- huraian mula -->
## Who it is for

OpenPLC is the open-source PLC runtime that schools and small machine builders use. In OpenPLC the scan loop, web UI, Modbus server and plugins all run on one general-purpose OS. While porting it, I found that one stuck log reader could stall the whole runtime. Patch 0009 fixes that.

PLCs are a market QNX names itself: its [industrial automation page](https://qnx.software/en/industries/industrial-automation) lists programmable logic controllers first among the applications it powers. QNX keeps each part in its own process. In this port the web server and the advisor run as other users. They can read the PLC state. They cannot write its outputs. Measured on the QNX target:

- I ran 4 CPU hogs at priority 12, above the REST server (10) and below the PLC's `/dev/openplc` thread (20). The REST server stopped answering. The watchdog never tripped, and the tank level stayed between 303 and 786, inside its 200 to 900 limits. The runtime's own scan counter: 0 of 5398 scans finished late.
- I killed the REST server with kill -9. The PLC kept running and the end-to-end test still passed 21 of 21.
- Other users tried 34 attacks on the PLC, including a user with the service's own abilities. QNX refused all 34.
- When the scan stops, a watchdog moves the outputs to a safe state. 17 of 17 checks pass.

These counts are for my own code on an emulated CPU.

The first users are students. In June 2026 BlackBerry and UKM announced that UKM is the first university in ASEAN to bring QNX Everywhere into its curriculum, as an elective ([press release](https://qnx.software/en/press-release/2026/blackberry-and-ukm-partnership-to-advance-industry-5-0-in-malaysia-with-qnx-everywhere)). A course like that needs a PLC to practise on. This one needs no lab hardware. The codelab goes from a fresh QNX image to a running tank program in 12 steps, in English and Malay.

## What it does

OpenPLC Runtime v4, an open-source IEC 61131-3 PLC, now builds and runs on QNX 8.0. A program made in the OpenPLC Editor is uploaded over the REST API and compiled on the target with QNX's own clang. The scan cycle, web server, Modbus TCP and debug WebSocket run on QNX.

My plugin `qnx_resmgr` is a QNX resource manager that serves the PLC's inputs and outputs as files under `/dev/openplc`. `echo 450 > /dev/openplc/iw/0` sets the tank level. Writes to outputs fail with `EACCES`.

## How I built it

I used the QNX 8.0 Quick Start Target Image (QSTI) for QEMU. Upstream is pinned at v4.3.2, because v4.4.0 adds a licensing module with a hardware ID. The port is 9 small patches. Each one comes from an error I saw on the target and is guarded, so Linux builds do not change.

## Other OpenPLC work on QNX

Two other people ported OpenPLC to QNX 8.0, and I credit both. Zen-cronic cross-built the v4.4.0 core and sent the first QNX changes upstream. tsang326 cross-built v4.4.0 for aarch64 with a Modbus TCP plugin. What this entry adds: the whole runtime built on the target, PLC I/O as files, `slm` restart, and upstream's own test suites run on QNX.

## Evidence of QNX use

`plugins/qnx_resmgr/qnx_resmgr_dev.c` (resource manager), `port/qnx/openplc-ctl.sh` (`slm`) and `scripts/qnx-nonroot.sh` (`on -u`). Every log in `results/qnx/` starts with the target's `uname -a`. In the video: the `/dev/openplc` files at 0:34, the refused write at 0:46, kill -9 at 0:51, the watchdog at 1:01.

## Tested on the target

OpenPLC's own suites ran on QNX: end-to-end 21 of 21, C++ 6 of 6, pytest 466 of 489. 21 of the 23 pytest failures also fail on Linux at the same upstream commit, so they are upstream's own (`results/qnx/T2.md`). 8 of 11 OpenPLC programs from other people's repositories compiled and ran.

## Upstream

Each patch has its own upstream issue: openplc-runtime #298 to #306. On 14 December an OpenPLC contributor replied on all nine: "it's now in our pipeline." I also confirmed two of Zen-cronic's pull requests, #288 and #293, on my target.

The two Python packages the Modbus plugin needs are pull requests to qnx-ports/aports. On 14 December a qnx-ports reviewer tested #983 (pyserial) on a Raspberry Pi 5 and approved it. #984 (pymodbus) is in review.

## What's next

Send the OpenPLC package itself to qnx-ports. The recipe is in `aports/extra/openplc-runtime`, and the installed package already passed the end-to-end test 21 of 21 on my lab image. After that, a run on aarch64.

## Limitations

- Tested only on the QSTI for QEMU, x86_64.
- No numbers about QNX itself.
- OPC UA, S7comm and EtherCAT are off.
- Educational prototype, not for controlling real machinery.

## How it meets the judging criteria

**Technological Implementation.** A real port, built on the target, checked by upstream's own test suites on QNX.

**Design.** One installer, one settings file, a tank page that shows the PLC's state, and a web replay of it.

**Potential Impact.** A PLC lab with no hardware for QNX courses like UKM's, in English and Malay. PLCs are a market QNX already serves. The hog test is why a PLC belongs on a real-time OS.

**Innovation & AI Creativity.** PLC I/O as files under `/dev/openplc` on a fixed-priority channel (`_NTO_CHF_FIXED_PRIORITY`), `slm` start and restart, and a service without root under `on -u` with four abilities. The AI part is an advisor that explains the tank in English and Malay. It runs as its own user, cannot write an output, and the PLC never waits for it.
<!-- huraian akhir -->

## Built with

qnx, qnx-sdp-8.0, qemu, c, c++, python, openplc, modbus

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- Submit: I press it myself, close to the deadline.
