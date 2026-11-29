id: run-openplc-on-qnx
title: Run an open-source PLC on QNX 8.0 (no hardware needed)
summary: Install OpenPLC Runtime v4 on QNX 8.0 in QEMU, run a water tank program, and drive its inputs through a QNX resource manager at /dev/openplc.
categories: Porting & Open Source
tags: intermediate
platforms: QEMU
published: 2026-12-11
featured: false
status: draft
authors: Aiman Malib
feedback_link: https://github.com/aimanmalib/openplc-qnx/issues

<!--
Skeleton. Each step lists what it will teach and what the reader should see. Commands and
screenshots are filled in from real runs on the target; scripts/codelab-arahan.py extracts
the command blocks so the T5 clean-image run executes exactly what this page says.
-->

# Run an open-source PLC on QNX 8.0 (no hardware needed)

## Overview
Duration: 3:00

You will install OpenPLC Runtime v4 on QNX 8.0 running in QEMU, load a small water tank program,
and watch the PLC control a simulated pump. Then you will read and write the PLC inputs as plain
files under `/dev/openplc`, served by a QNX resource manager, and change that resource manager.

This is an educational prototype, not for controlling real machinery.

### What you'll learn

- How a PLC scan cycle runs as real-time threads on QNX
- How a QNX resource manager turns `read` and `write` on a path into messages
- How to change `io_read` and `io_write` for one PLC input

### What you'll need

- QNX 8.0 Quick Start Target Image (QSTI) running in QEMU. Follow the official codelab for
  [Ubuntu](https://qnx.github.io/codelabs/setup-qsti-qemu-on-ubuntu/) or
  [WSL](https://qnx.github.io/codelabs/qsti-qemu-on-wsl/) first.
- About an hour. No PLC hardware.

## Install OpenPLC Runtime with one command
Duration: 8:00

Copy this repository to the target and run `port/qnx/install-qnx.sh` as root. It installs the
packages with `apk`, fetches the pinned upstream tag, applies the QNX patches and builds natively
with clang.

### What you should see

The installer prints one line per step and ends with the next command to run.

## Start the service
Duration: 3:00

Start the `openplc-runtime` OpenRC service and check its status.

### What you should see

The service reports `started`, and the REST server answers on port 8443.

## Load the tank program
Duration: 6:00

Two ways: upload the Editor project from OpenPLC Editor, or upload the payload in
`demo/tank/payload/` with `curl`. The `curl` path needs no Editor.

### What you should see

The runtime compiles the program on the target and switches to the `RUNNING` state.

## Watch the tank
Duration: 4:00

Start `demo/tank/plant.py` and `demo/tank/web.py` and open the tank page.

### What you should see

The level falls, the pump starts below 300 and stops above 800.

## Move a PLC input from the shell
Duration: 5:00

List `/dev/openplc`, read `qx/0.0` (pump), then write `1` to `ix/0.3`, the stop input (simulated).

### What you should see

The pump output goes to 0 and stays off while the stop input is 1.

## Inside the resource manager
Duration: 8:00

Read the plugin source: how `resmgr_attach` registers `/dev/openplc`, and how `io_read` and
`io_write` serve one path from the shadow image without ever touching the scan cycle buffers.

### What you should see

You can point to the line where a write to `ix/0.3` lands in the shadow image.

## Stop the web server, keep the PLC
Duration: 4:00

Kill the REST server process and watch the tank page and `/dev/openplc/qx/0.0`.

### What you should see

The PLC keeps controlling the tank while the server is down, and the service restarts the server.

## Why this needs a real-time OS
Duration: 4:00

FIFO priorities for the scan threads, priority inheritance on the shared locks, and a resource
manager thread that does not inherit client priority. Links to the QNX documentation; nothing
here is measured.

## Exercises
Duration: 10:00

1. Change the pump thresholds and reload the program.
2. Add a low-level alarm output.
3. Write a shell script that acts as a level sensor by writing to `/dev/openplc/iw/0`.

## Troubleshooting
Duration: 3:00

What to check when the install, the compile or the service fails.

## Next steps
Duration: 2:00

Where to go from here: the upstream OpenPLC project, the QNX resource manager documentation, and
this repository's issues.
