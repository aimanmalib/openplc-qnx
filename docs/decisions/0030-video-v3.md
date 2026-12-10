# ADR 0030: Video version 3 shows the problem first, the layout, the code and the upstream work

- Status: accepted
- Date: 2026-12-10
- Revises: ADR 0027 (scene list and length)

## Context

Version 2 (94 s) opened on proof but not on the problem. It had no diagram of how the pieces fit,
showed no code from the resource manager, did not show the patches, and said nothing about the
packaging recipes written for `qnx-ports/aports`. The install scene showed the line
`Error: Could not run showmem` from the build log. The QNX target was offline, so no new take could
be recorded, and there is still no recorded OpenPLC Editor clip.

## Decision

- Version 3 is cut from the same takes as version 2 (`results/qnx/video-takes.log`). It is 150 s,
  under the 170 s plan and the 3-minute rule.
- Five new spoken lines, in my voice like the others: the claim at the start ("kill the web server,
  the PLC keeps running"), the layout, the `io_open` check, the patches, and the recipes upstream.
  The other seven lines are unchanged.
- New scenes, all drawn from repository data:
  - a layout diagram whose parts appear as they are named (`plc_main` with the scan cycle, the
    `qnx_resmgr` thread and `/dev/openplc`, the REST server over a unix socket, `slm`);
  - `io_open` copied from `plugins/qnx_resmgr/qnx_resmgr_dev.c`, with the write-flag check lit;
  - the eight patch titles, three of them with their reason;
  - the three recipes with their logs and where each one stands upstream.
- The install scene stops before the `showmem` line appears and resumes after the build lines that
  print durations have scrolled away. No timing figure from the target is on screen. The `showmem`
  line is on screen from media 10.57 s of the install take (measured frame by frame), so the first
  cut covers media 3.6–10.4 s; a cut ending at 10.6 s left it visible for one frame.
- Where each recipe stands upstream is a word in `video/filem.json` (`h1_keadaan` to `h3_keadaan`),
  not in the narration. When a pull request opens or merges, only that word changes and the video is
  built again; the spoken line stays true either way.
- Still no Editor scene, for the reason in ADR 0027.

## Consequences

- Unit tests keep the code excerpt equal to the plugin source, the patch titles equal to
  `patches/`, and the install cut clear of the `showmem` line.
- The captions file `docs/hantar/sari-kata.srt` is generated from the built video; a copy sits next to
  the mp4 for the upload.
- The code and file names use Liberation Mono, embedded from `video/fonts/` (SIL Open Font License,
  licence beside the file). Without an embedded face the renderer drew the code card in a
  proportional face that joined `->` into an arrow; those first renders were discarded. A unit test
  keeps the face embedded.
- The YouTube link changes when version 3 is uploaded; README, slides and the form text keep version
  2 until then.

## Undo

Check out the `video/` sources of ADR 0027's commit and build again; version 2's voice files are
still in the cache.
