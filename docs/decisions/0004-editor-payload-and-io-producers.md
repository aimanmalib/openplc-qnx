# ADR 0004: Building the payload with the Editor, and where the tank I/O comes from

- Status: accepted
- Date: 2026-11-29

## Context

Slice P2b builds the tank program payload with the real OpenPLC Editor, not by hand. The runtime at
the pinned tag (v4.3.2) advertises `minEditorVersion` 4.3.3. I used Editor 4.3.5 (AppImage, extracted,
no FUSE), the release the ladder import in ADR 0003 was read against.

Two things came up when the Editor ran:

1. The packaged Editor turns off Node's inspector, so Playwright's Electron launcher cannot attach.
   Chromium's DevTools port still works, so the driver starts the Editor with
   `--remote-debugging-port=0` and connects over CDP. Under Xvfb the window opens at 800x573, which
   the Editor treats as a phone and refuses, so the driver sets a desktop viewport first.
2. The first build was refused: "Compilation aborted: 4 located variables have no producer." Since
   4.3.3 the Editor checks that every located address has something behind it, and it writes
   `image.conf`, which runtime v4 uses to size its I/O image. On plain Runtime v4 an input (`%IX`,
   `%IW`) can only be produced by a remote device (Modbus TCP master) or EtherCAT. A Modbus server
   backs outputs (`%QX`, `%QW`) only, and only for counts that are written down explicitly. The PRD
   names the addresses (`%IW0` level, `%IX0.3` stop input, `%QX0.0` pump, `%QX0.1` alarm) but not
   their producer. The Editor wins here; the addresses stay as the PRD has them.

## Decision

- `demo/tank/program.json` gains a `fieldbus` block. The generator writes into the Editor project:
  - a Modbus TCP remote device `plant` at 127.0.0.1:5020 (slave id 1, 20 ms cycle,
    `keep-last-value` on error): function code 4 reads input register 0 into `%IW0`, function code 2
    reads discrete inputs 0..3 into `%IX0.0`..`%IX0.3`;
  - the runtime's Modbus server on port 502 (the guest port in PRD K2), publishing 8 coils (`%QX0.x`)
    and, read-only, 8 discrete inputs and 1 input register, so one client sees the whole tank.
- The plant simulator (slice P4) therefore serves Modbus TCP on 127.0.0.1:5020 for the inputs.
  With `/dev/openplc` (P12), inputs written there are kept while the plant's Modbus server is not
  running, because the remote device keeps the last value when it cannot connect. P4/P12 decide
  how the two paths are used together; this ADR only fixes what the Editor needs to build.
- The committed payload is `demo/tank/payload/program.zip`, the bundle the Editor uploads, zipped
  with sorted names and fixed timestamps (`scripts/payload.py`), plus `MANIFEST.txt` with the Editor
  and STruC++ versions, the AppImage sha256, `PROGRAM_MD5` and a sha256 per file. The extracted
  sources are not committed: they are the Editor's and STruC++'s files and keep their own licence
  lines, which I do not edit.
- `scripts/linux-run-payload.sh` checks the payload on Linux: it builds an image from the upstream
  Dockerfile at the pinned commit (`openplc-qnx-runtime:v4.3.2`), uploads `program.zip` through the
  REST API (first admin, JWT, upload, compile, start) and reads the status for 60 s.

## Consequences

- O4 (owner builds in the Windows Editor) is not needed: the payload builds headless here.
- Rebuilding needs `xvfb-run`, Node and network access to the Editor release; the first build in a
  fresh profile spends about 3 minutes installing the Editor's Arduino components.
- While no plant is running, the runtime logs "Connection to (127.0.0.1, 5020) failed" every cycle.
  The PLC still runs; the inputs stay at their last value (zero at start).

## Rollback

Remove the `fieldbus` block and the two project entries; the Editor will then refuse the build, so
the fallback is the PRD's O4 (build in the owner's Editor) with the same refusal, or dropping located
inputs from the program.
