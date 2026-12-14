# ADR 0036: The Editor clip is recorded on the home machine from the real Editor and the runtime on QNX

- Status: accepted
- Date: 2026-12-11
- Supersedes: ADR 0022, the "Editor clip is a still" part only (the terminal and page takes stay as decided there)

## Context

ADR 0022 left the Editor out of the video takes: `scripts/editor-build.mjs` built the tank program but did
not connect to a runtime, and the owner's Windows recording (`docs/hantar/RAKAM-EDITOR.md`) was the planned
replacement. The video uses a still of the Editor build. A 30 to 60 s clip of the Editor uploading the tank
program to the runtime on QNX shows the claim better than a still, and the owner's guide names a clip
recorded on the home machine as its default.

## Decision

1. **Same Editor, recorded here.** `scripts/editor-clip.sh` runs the Editor from `UPSTREAM editor_version`
   (the AppImage `editor-build.sh` extracts), headless under Xvfb, and drives it with Playwright over CDP
   (`scripts/editor-clip.mjs`), with the selectors of the Editor's own end-to-end tests at that tag.
2. **What happens is data.** `demo/tank/video/editor-steps.json` holds the mode, the steps (open the project,
   device screen, runtime address, Connect, login, Build and upload, wait for `PLC: RUNNING`, Debugger, the
   program tab with live values), the holds, the timeouts and the clip length. Changing the take means
   editing that file; the driver only knows the actions.
3. **Mode a, with mode b as the fallback.** Mode a uses the Editor's own *Build and upload*. Mode b is a
   switch in the steps file: the Editor builds (*Build only*) and the program goes up over the runtime's
   REST API (`scripts/rtclient.py`), the API the Editor uses; the log says which mode ran. Mode a works on
   the lab target, so mode b stays unused.
4. **Recording.** Playwright cannot record a window it reaches over CDP, so `ffmpeg -f x11grab` grabs the Xvfb
   display, one segment per run of recorded steps, joined by stream copy into `editor.webm` outside the
   repository. Steps with `record: false` run with the recorder stopped: the login (the password is never
   on a frame, in the log or in the repository; the runtime user file is passed as `OPENPLC_QNX_ADMIN_FILE`)
   and the waits for the upload to compile and the PLC to start. The log lists every step as recorded or
   not, so the cut is visible. The finished 1920x1080 H.264 clip is made from `editor.webm` elsewhere and
   added with `editor-clip.sh --final`.
5. **Window size.** Electron answers neither CDP `Browser.setWindowBounds` nor `window.resizeTo`, and Xvfb has
   no window manager, so the driver sizes the top-level window to the screen with Xlib (ctypes) before the
   first step.
6. **Connection.** The Editor always talks to port 8443 of the address typed on its device screen. The script
   opens an SSH tunnel from `127.0.0.1:8443` (`CLIP_RUNTIME_IP` to change the address) to the runtime's HTTPS
   port on the target. The 18443 in the owner's Windows guide is a lab port the Editor would not reach.
7. **The tank moves.** `demo/tank/plant.py --io modbus` runs on the target during the take (the Editor project's
   Modbus device `plant`, ADR 0004), so `level` and `pump` change in the Editor's live values.
8. **Log.** `results/qnx/editor-clip.log` starts with the QNX header (`qnx_log_header`), lists each step PASS or
   FAIL, and ends with the raw and final clip lengths and sha256. It carries no timing figure of the target
   (M1): the waits are not recorded and not timed. `editor-clip.sh --check` refuses a log with a FAIL, without
   the QNX header, with a password, or whose final clip is outside `clip.min_s`..`clip.max_s`.

## Consequences

- Recording = `OPENPLC_QNX_ADMIN_FILE=<runtime user file> bash scripts/editor-clip.sh` (through the host's browser-test queue)
  with the target online, then the transcode, then `scripts/editor-clip.sh --final <clip.mp4>`. End with
  `openplc-ctl restart` on the target (ADR 0015).
- The Editor's console in the clip shows its own wall-clock stamps on the upload lines; no duration is shown
  or written.
- Undo: delete `scripts/editor-clip.{sh,mjs}`, `demo/tank/video/editor-steps.json`, the test and the log; the
  video keeps the still from ADR 0022.
