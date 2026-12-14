# ADR 0065: Video version 5 shows the process IDs of the terminal next to them

Status: accepted (14 Dec 2026).

## Context

In version 4 (ADR 0057) the kill -9 scene put a table of process IDs next to the recorded terminal, but the
numbers in the table came from an older run. The terminal printed `150347810` for `plc_main` and `150269985`
for the REST server; the table said something else. A judge who pauses the video sees two sets of numbers.
The terminal cut also ended before the second `pidin`, so the "After" column had nothing on screen to match.

## Decision

- The table takes its numbers from the same take. `video/pidin-take.txt` holds the two `pidin` runs and the
  `openplc-ctl status` line, read from frames of the take, with the second in the take where each prints.
- The scene uses two cuts of the take: `t-e` shows the first `pidin` and the kill, `t-f` the restart by slm
  and the second `pidin`. The "After" column wipes in when the second `pidin` prints.
- `tests/unit/test_video_pids.py` checks the table against that file, the first REST server ID against
  `results/qnx/video-takes.log`, and the cut and wipe times against the print time.
- Voice, length (135 s) and the other scenes do not change. Render goes through the memory-capped build
  path, as in ADR 0057.

## Rollback

Check out the `video/` sources before this ADR and build again; version 4 stays in the drop folder and on YouTube.
