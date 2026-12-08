# ADR 0027: Video version 2 is cut from the existing takes, with no Editor scene

- Status: accepted
- Date: 2026-12-08
- Revises: ADR 0022 (the Editor still in the install scene)

## Context

The first video said the program is built in the OpenPLC Editor while the screen showed the installer
log, and it had no recording of the Editor. The `kill -9` scene cut away before the second `pidin`, so
the process IDs before and after were never on screen together. The test results sat on one static
table for about 19 seconds. The QNX target was offline when version 2 was made, so no new take could be
recorded.

## Decision

- Version 2 uses only the takes already listed in `results/qnx/video-takes.log`.
- No Editor scene and no Editor sentence in the narration. The install line now ends with the service
  starting under slm, which the `install` take shows. The Editor build stays documented in the codelab.
- The `kill -9` scene runs the `tank-term` take through the second `pidin`, and a table beside it shows
  the PIDs the take printed: plc_main 18141217 before and after, the REST server 18014240 then 19333152.
- The test card shows one row per suite (21 of 21, 6 of 6, 466 of 489), each with the result file it
  comes from, and each figure appears as it is spoken. The status table follows for the last sentence.
- The words on screen live in `video/filem.json`; scene times in `video/index.tmpl`.

## Consequences

- Only the install line was voiced again; the other six lines are unchanged.
- The video is 94 s, under the 135 s plan and the 3-minute rule.
- When the target is back, a recorded Editor upload can return as its own scene (see `docs/hantar/SKRIP-VIDEO.md`).
