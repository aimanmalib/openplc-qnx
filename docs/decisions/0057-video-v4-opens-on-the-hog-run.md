# ADR 0057: Video version 4 opens on the CPU hog run recorded on the target

- Status: accepted
- Date: 2026-12-12
- Revises: ADR 0030 (scene list, length and takes)

## Context

Version 3 (150 s) opened on a claim over the tank page and had no CPU hog run, watchdog, attacks, advisor,
Editor, second codelab or comparison of the three QNX ports. Its narration said "eight patches" and
"recipes ready for qnx-ports"; the repository now has nine patches with upstream reports and two open
aports pull requests. A live take of the hog run cannot be filmed: under four hogs at priority 12 every
server at priority 10 stalls, sshd and the `pipe` manager included, so the SSH tunnel to the tank page
stops too.

## Decision

- The opening scene draws the hog run from data recorded on the target. `hog_watch.py --record` writes
  each `/dev/openplc` reading under the hog (sample number, level, pump, alarm, PLC state; no clock) after
  the hog ends; `scripts/qnx-cpuhog.sh` copies it to `results/qnx/hog-record.jsonl`, and
  `scripts/video-hog.py` turns it into SVG geometry in `video/filem.json`. A unit test keeps the two equal.
  The late-scan count on screen is labelled as the traced run of the same test (`beban-trace.log`).
- Twelve spoken lines in my voice, 135 s, in the order of the plan: hog run, the Editor upload, the layout
  with priorities 20 / 12 / 10, `/dev/openplc`, `kill -9` and `slm`, the watchdog (17 of 17), attacks
  (34 of 34), the advisor, nine patches with their reports and the two aports pull requests, the three
  ports side by side, OpenPLC's own tests, both codelabs.
- Existing takes are reused where they show the claim (tank terminal and page, advisor, Editor); the two
  safe-state codelab takes are new. Figures on screen are checked against their logs by unit tests.
- Rendered through `berat` with a memory cap; loudness by the video tool's final step (−16.5 LUFS, −3.3 dBTP).
  The file goes to the drop folder as `openplc-qnx-demo-v4.mp4` and, because the plan's gate reads that name,
  as `openplc-qnx-demo-v3.mp4` too; the uploaded 150 s file is kept as `openplc-qnx-demo-v3-150s-dimuatnaik.mp4`.

## Consequences

- The YouTube title and description are `docs/hantar/YOUTUBE.txt`. README, slides and the form keep
  the version 3 link until version 4 is uploaded (slice P9b).
- The cells for the other two ports avoid naming another operating system; they say "cross-built on a host".

## Undo

Check out the `video/` sources of ADR 0030's commit and build again; the v3 file is still in the drop folder.
