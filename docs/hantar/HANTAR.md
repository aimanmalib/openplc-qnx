# Submission text: OpenPLC Runtime on QNX 8.0

## How to use this file

This is the text for the QNX Global Hackathon form, one section per form field. Copy each field as it is. The
description is the part between the two comment markers in "About the project". Every number in it comes from a log
under `results/` and is listed in `EVIDENCE.md`. Run `python3 ~/hackathon/semak_hantar.py 2026-qnx-global-hackathon`
after any edit. Every form field with its limit, step by step, is in [`BORANG.md`](BORANG.md).

## Project name

OpenPLC Runtime on QNX 8.0

## Tagline

An open-source PLC that builds and runs on QNX 8.0, with its inputs and outputs served as files by a QNX resource manager.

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
## Inspiration

In June 2026 BlackBerry QNX and Universiti Kebangsaan Malaysia (UKM) announced that UKM would be the first university
in ASEAN to integrate QNX Everywhere into its curriculum, to build skills
for Industry 5.0 in Malaysia ([press release](https://qnx.software/en/press-release/2026/blackberry-and-ukm-partnership-to-advance-industry-5-0-in-malaysia-with-qnx-everywhere)).
The hackathon page says QNX runs "factory floors", and factory floors run on PLCs. Students learn control on PLC lab
hardware, and that hardware is expensive. I wanted an open-source PLC that a student can run on QNX with only a laptop.

## What it does

OpenPLC Runtime v4, an open-source IEC 61131-3 PLC, now builds and runs on QNX 8.0. A program made in the OpenPLC
Editor is uploaded over the REST API and compiled on the QNX target with its own clang. The scan cycle, the web server,
Modbus TCP and the debug WebSocket run on QNX.

My plugin `qnx_resmgr` is a QNX resource manager that serves the PLC's inputs and outputs as files under
`/dev/openplc`. A shell script can be a sensor: `echo 450 > /dev/openplc/iw/0` sets the tank level. Writes to outputs
fail with `EACCES`, because outputs belong to the PLC. On QNX a server thread normally runs at the priority of the
client it serves, so the channel uses `_NTO_CHF_FIXED_PRIORITY` and a busy client cannot push the I/O thread above the
PLC's scan.

A tank demo shows it working, and a codelab in English and Bahasa Melayu walks through it in 12 steps.
An advisor process, not root, reads `/dev/openplc` and explains the tank in English and Malay; it cannot write.

## How I built it

I used the QNX Quick Start Target Image (QSTI) for QEMU from QNX SDP 8.0. Upstream is pinned at
v4.3.2, because v4.4.0 adds a licensing module with a hardware ID. The port is 9 small patches. Each one comes from an
error I saw on the target and is guarded, so Linux builds do not change.

## Other OpenPLC work on QNX

Two other people ported OpenPLC to QNX 8.0 in the same week, and I credit both. Zen-cronic cross-built the v4.4.0
core and sent the first QNX changes upstream (openplc-runtime #286, #287, #288, #293 and qnx-ports/build-files#357).
tsang326 cross-built v4.4.0 for aarch64 with a Modbus TCP plugin and ran 12 published programs, 7 unchanged.

What this entry adds: the whole runtime built on the target with QNX's own clang, including the web server and Editor
upload; PLC I/O as files under `/dev/openplc`; `slm` start and restart; and OpenPLC's own suites run on the target.

## Evidence of QNX use

`plugins/qnx_resmgr/qnx_resmgr_dev.c` (resource manager), `patches/0008-*.patch` (`ThreadCtl`),
`port/qnx/openplc-ctl.sh` (`slm`) and `scripts/qnx-nonroot.sh` (`on -u`). Every log in `results/qnx/` starts with the
target's `uname -a`.

## Tested on the target

OpenPLC's own suites ran on QNX: end-to-end 21 of 21 steps, C++ tests 6 of 6, pytest 466 of 489 applicable. Each of
the 23 failures has a written reason, and 21 of them also fail on upstream Linux. A 30 minute run stayed `RUNNING`
with no watchdog fault. The English codelab's commands, run in order on a fresh image, end with the tank running.
8 of 11 OpenPLC programs from others' licensed repositories also compiled on the target and ran; the other 3
fail in the Editor, not the port.

## Upstream

Open pull requests: qnx-ports/aports#983 (pyserial), qnx-ports/aports#984 (pymodbus),
qnx-ports/psutil#2 (four process fixes) and qnx/qnx-agent-skills#6 (a resource manager skill). Issues:
Autonomy-Logic/openplc-runtime #298 to #305, one per port patch, and qnx-ports/aports#985
(`openssl req -addext` crash). Comments on Zen-cronic's #288 and #293 confirm two patches on my target.

## Challenges I ran into

QSTI refuses SSH logins as root, so every step runs as `qnxuser` with `sudo`. It has no OpenRC, so the service runs
under `slm`. The image's psutil broke the REST server's process checks. QNX refuses `SCHED_OTHER` at priority 0,
which stopped the PLC's start and stop worker until I gave it a valid priority.

## Accomplishments that I'm proud of

When I kill the REST server, the PLC keeps scanning. When I freeze the PLC core, a watchdog process holds the pump off and restarts it.

## What I learned

A resource manager is a short path from a PLC's memory to every other program on the system. A pinned upstream tag
and one patch per error keep a port easy to review.

## What's next

I want the open pull requests merged and the skill lesson sent. After that, a board that QNX supports, with real
inputs and outputs.

## Limitations

- Tested only on the QSTI for QEMU, x86_64. No other board or architecture is claimed.
- QEMU is an emulator, so I publish no timing figures.
- OPC UA, S7comm and EtherCAT are off.
- Educational prototype, not for controlling real machinery.

## How it meets the judging criteria

**Technological Implementation.** A real port, built on the target, checked by upstream's own test suites on QNX.

**Design.** One installer, one settings file, and a tank page that shows the PLC's state.

**Potential Impact.** A free PLC lab for QNX courses like UKM's, with a Bahasa Melayu codelab.

**Innovation.** PLC I/O is a set of files under
`/dev/openplc`, served by a resource manager on a fixed-priority channel (`_NTO_CHF_FIXED_PRIORITY`). `slm` starts
the runtime at boot and restarts it after a crash. Started with `on -u` and four abilities, the service runs without root
(34 of 34 attacks refused). A QNX branch pins PLC threads with `ThreadCtl` run masks.
<!-- huraian akhir -->

## Built with

qnx, qnx-sdp-8.0, qemu, c, c++, python, openplc, modbus

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- Submit: I press it myself, close to the deadline.
