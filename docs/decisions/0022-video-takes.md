# ADR 0022: Raw video takes are recorded from the target by one script; the Editor clip is a still

- Status: accepted
- Date: 2026-12-01

## Context

PRD 8 builds the demo video from (a) terminal recordings of the target, (b) the tank page recorded through
the host's browser queue, (c) an Editor clip and (d) title cards, in a fixed scene order. The red team (P9)
asked for an Editor clip recorded on the host through an SSH tunnel to the guest's runtime. The QNX licence
(M1) forbids publishing timing figures or a comparison with another operating system.

## Decision

- `scripts/qnx-video-takes.sh` records every take in one run and writes `results/qnx/video-takes.log` (header,
  checks, file names, lengths, sha256). The video files stay outside the repository (`OPENPLC_QNX_RAKAMAN`,
  default `~/.local/state/openplc-qnx/rakaman`); slice P23 embeds them.
- What the terminal shows is data: `demo/tank/video/install-steps.txt` and `terminal-steps.txt`, one command per
  line plus `@say`/`@pause`. `scripts/video-terminal.sh` types each command and really runs it as root on the
  target; nothing on screen is faked. Changing the take = edit the steps file and run the script again.
- The terminal take and the tank page take run on one clock, with the tank program uploaded with the
  `/dev/openplc` plugin on and `plant.py`/`web.py --io devfs` on the target, so the stop input in the terminal
  and the pump on the page match in the edit.
- The installer take is the installer's second run on the lab image (a full clean run takes minutes and is in
  `results/qnx/install-bersih.log`); the script says so on screen.
- No Editor clip in P22: the existing Editor drive (`scripts/editor-build.mjs`) builds but does not connect to a
  runtime, and driving the Editor's device screen is new work. PRD 3 puts "Editor clip in the video" in the cut
  order. The 35–70 s scene uses the real Editor build still (P2b) and names the REST upload; the owner's Windows
  clip (`docs/hantar/RAKAM-EDITOR.md`) replaces it when it arrives.
- `docs/hantar/SKRIP-VIDEO.md` and `sari-kata.srt` (English, the owner's voice, 168 s) follow PRD 8's scene
  table; there is no Linux-versus-QNX scene and no timing figure.

## Consequences

- Re-recording = `bash scripts/qnx-video-takes.sh` (through the host's browser-test queue) with the target online.
- The run ends with `openplc-ctl restart`, because an upload right after `kill -9` of the REST server can hang
  (ADR 0015). The lab image is left with the tank program loaded and `/dev/openplc` on.
