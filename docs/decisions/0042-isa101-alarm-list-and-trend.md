# ADR 0042: Tank page in the ISA-101 manner: alarm list, level trend, watchdog row

- Status: accepted
- Date: 2026-12-12
- Extends: ADR 0031 and 0037 (advisor panel), ADR 0040 (heartbeat watchdog)

## Context

The tank page already used neutral greys and kept colour for the alarm. Three things that an
operator display in the ISA-101 / ISA-18.2 manner has were missing:

- an alarm list with acknowledgement, so an alarm that came and went is still seen;
- a trend, so the level's direction is visible, not only its value;
- the scan watchdog (ADR 0040). `/api/tank` carried its state, but the page did not show it.

The page also had a red banner for the high level alarm. It said the same thing as the alarm row,
and it vanished as soon as the level dropped.

## Decision

1. **Alarm list in place of the banner.** Each alarm follows the ISA-18.2 states: active and not
   acknowledged (tinted row and an Acknowledge button), active and acknowledged (coloured text,
   no button), cleared and not acknowledged (grey text, hollow shape, button). An acknowledged
   alarm that clears leaves the list. With no alarms the list says so.
2. **Priority is a shape and a colour**: high = red diamond, medium = amber triangle, with the
   priority as the shape's accessible name. This way the list does not depend on colour alone.
3. **Acknowledgement is local to the page.** It does not write to the PLC, the plant or the
   watchdog, and the page says so. A shared alarm journal would need a writer outside the PLC loop
   and a store. That is more than a demo needs, and the PLC's alarm output stays the record.
4. **What the list shows is set in `tank.toml [hmi]`**: the alarms, their order and priority, and
   the trend span `trend_s`. The page knows three conditions (`ALARM_TEST` in `page.html`):
   `level_high` (alarm output on), `watchdog_trip` (watchdog state file reads safe) and
   `plc_not_running` (level present, but the outputs do not answer or the runtime word is not
   RUNNING). Alarm text is in `teks.json`, in EN and BM.
5. **Trend** of the last `trend_s` seconds, kept in the page's memory as it polls (nothing is
   stored on the target). It has the same low, high and alarm marks as the vessel, read from
   `program.json`: dashed grey for the pump marks and a thin red line for the alarm. A poll with
   no level breaks the line instead of drawing a false slope.
6. **Watchdog row** in the readouts: Armed, Waiting for the first scan, Idle, Tripped (red, the
   outputs are held at `tank.toml [watchdog].safe_outputs`) or Not running.

## Consequences

- The page still has no outside assets and no build step, and it still reads `/api/tank` only.
- Each browser keeps its own acknowledgements. Two operators can see different list states. The
  page note says this.
- Undo: restore `page.html`, `teks.json` and `tank.toml` from the commit before this ADR. The API
  did not change.
