# Submission text: OpenPLC Runtime on QNX 8.0

## How to use this file

This is the text for the QNX Global Hackathon form, one section per form field. Copy each field as it is. The
description is the part between the two comment markers in "About the project". Every number in it comes from a log
under `results/` and is listed in `EVIDENCE.md`. Run `python3 ~/hackathon/semak_hantar.py 2026-qnx-global-hackathon`
after any edit.

## Project name

OpenPLC Runtime on QNX 8.0

## Tagline

An open-source PLC built and running natively on QNX 8.0, with its I/O served as files by a QNX resource manager.

## Category

Open-Source Contribution & Ports. Bonus prizes this entry fits: Best Codelab / Tutorial, Best use of QNX-specific
Technologies.

## Links

- Repository: https://github.com/aimanmalib/openplc-qnx
- Upstream project (referenced by URL, not forked): https://github.com/Autonomy-Logic/openplc-runtime
- Upstream pull request: none opened.
- Codelab (English): https://aimanmalib.github.io/openplc-qnx/codelab/en/
- Codelab (Bahasa Melayu): https://aimanmalib.github.io/openplc-qnx/codelab/ms/
- Video: the YouTube link, set to Public.

## About the project

<!-- huraian mula -->
## Inspiration

In June 2026 BlackBerry QNX and Universiti Kebangsaan Malaysia (UKM) announced that UKM would be the first university
in ASEAN to integrate QNX Everywhere into its curriculum, with courses expected to start in late 2026, to build skills
for Industry 5.0 in Malaysia ([press release](https://qnx.software/en/press-release/2026/blackberry-and-ukm-partnership-to-advance-industry-5-0-in-malaysia-with-qnx-everywhere)).
The hackathon page says QNX runs "factory floors", and factory floors run on PLCs. Students who learn industrial
control need a PLC to practise on, and PLC lab hardware is expensive. I wanted a PLC lab that needs no hardware at
all: an open-source PLC on QNX 8.0, running in QEMU on a laptop.

## What it does

OpenPLC Runtime v4 now builds and runs on QNX 8.0. The PLC core and the user's program are compiled on the QNX target
with its own clang. The REST server, program upload, Modbus TCP and the debug WebSocket run there too. A service
starts the runtime at boot and restarts it after a crash. A small plugin, `qnx_resmgr`, is a QNX resource manager that
shows the PLC's inputs and outputs as files under `/dev/openplc`, so even a shell script can be a sensor. A tank demo
shows it working: a simulated tank, a PLC program that switches the pump, and a web page that draws both. A codelab in
English and in Bahasa Melayu teaches the whole path in 12 steps.

## How I built it

I worked on the QNX Quick Start Target Image (QSTI) for QEMU from the QNX Software Center (QNX SDP 8.0). Nothing is
cross-compiled. I pinned upstream at tag `v4.3.2`, referenced it by URL, and kept the port as 8 small patches. Each
patch comes from an error seen on the target and is guarded so Linux builds are unchanged. The installer is one shell
script with one settings file.

## Evidence of QNX use

- `plugins/qnx_resmgr/qnx_resmgr_dev.c`: `resmgr_attach`, `io_read` and `io_write`, a channel with
  `_NTO_CHF_FIXED_PRIORITY`, a `SCHED_RR` service thread.
- `patches/0008-*.patch`: CPU affinity with `ThreadCtl_r(_NTO_TCTL_RUNMASK, ...)`.
- `scripts/qnx-nonroot.sh`: the runtime as a non-root user with `on -u` and four abilities; each one left out
  loses one feature.
- `port/qnx/openplc-ctl.sh` and `install-qnx.sh`: service control with `slmctl`, start at boot with a second `slm`
  instance.
- `aports/extra/`: three `APKBUILD` recipes built on the target with `abuild`.
- `results/qnx/`: every log starts with the target's `uname -a`. OpenPLC's own tests on the target: end-to-end 21 of
  21 steps, C++ tests 6 of 6, pytest 466 of 489 applicable, each failure with a written reason.

## Challenges I ran into

The image has no OpenRC, so the service uses `slm`, QNX's own launcher. The image's psutil package broke the REST
server's process checks, so I patch it during install. Program upload disabled my plugin unless the upload bundle
carried its config. After a `kill -9` of the REST server, a later upload can stall until a restart. That issue is
still open and documented.

## Accomplishments that I'm proud of

The English codelab's commands, run in order on a fresh image, end with the tank running. The PLC core keeps scanning
while I kill the REST server, and the supervisor brings the server back.

## What I learned

A resource manager is a short path from a PLC's memory to every other program on the system. A pinned upstream tag and
one patch per error keep a port easy to review.

## What's next

Open the prepared contributions: three aports recipes, a pyserial patch and a psutil patch for QNX, and a lesson for
`qnx/qnx-agent-skills`. Run the service as a non-root user with the four tested abilities. Then test on hardware
that QNX supports.

## Limitations

- Tested only on the QSTI for QEMU, x86_64. No other board or architecture is claimed.
- QEMU is an emulator. This project publishes no timing figures and makes no timing claims about QNX.
- OPC UA, S7comm and EtherCAT are off.
- No public CI: under its licence QNX cannot run on public CI, so the target tests ran on my laptop.
- Educational prototype, not for controlling real machinery.

## How it meets the judging criteria

**Technological Implementation.** A real port, built on the target, checked by upstream's own test suites on QNX.

**Design.** One installer, one settings file, and a tank page that shows the PLC's state.

**Potential Impact.** A free PLC lab for QNX courses like UKM's, with a Bahasa Melayu codelab.

**Innovation & AI Creativity.** The port uses what QNX offers, not a Linux copy. PLC I/O is a set of files under
`/dev/openplc`, served by a resource manager on a fixed-priority channel (`_NTO_CHF_FIXED_PRIORITY`). `slm` starts
the runtime at boot and restarts it after a crash. Started with `on -u` and four abilities, the runtime needs no root
process (six cases tested). A QNX branch pins PLC threads with `ThreadCtl` run masks.
<!-- huraian akhir -->

## Built with

qnx, c, c++, python, openplc, qemu, modbus

## Questions on the form that only I answer

- Financial or Preferential Support from the sponsor: my own answer, in my own words.
- Submit: I press it myself, close to the deadline.
