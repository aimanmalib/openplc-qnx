# ADR 0047: a second gallery set at 3:2 for the submission form

- Status: accepted
- Date: 2026-12-12

## Context

The submission form's image gallery asks for 3:2. The cards in `docs/gallery/` are 1600 x 900 (16:9):
the slides and the README use them, so changing their size would change the deck. The form also cut
captions over 119 characters on the draft. The 16:9 set predates the HMI page (ADR 0042), the
watchdog (ADR 0040), the advisor (ADR 0037, ADR 0043) and the refused attacks (ADR 0041), so none of
them had a picture.

## Decision

- `deck/gallery.json` gets a `devpost` block: size 1500 x 1000, output `docs/gallery/devpost/`, the
  caption limit, a larger terminal font for the taller card, and 8 cards in form order. A card either
  reuses a 16:9 card by id (`use`, optionally with its own title and a shorter caption) or is defined
  there. `scripts/gallery.py` renders both sets with the same page code; `--set` picks one.
- The 8: tank page (thumbnail), architecture, `/dev/openplc` from a shell, watchdog trip, advisor,
  attacks, upstream end-to-end, codelab. Editor, kill of the REST server and the status table stay in
  the 16:9 set; the watchdog card shows the same recovery from a harder fault.
- A new card kind, `cases`, lists the attacks of the first block of `results/qnx/serangan.log`
  (attack, what it tried, the error) with the log's result line. A CASE line that is not `refused`
  fails the build. The caption names the count shown (23) and the total (34); a test ties the
  shown count to the log.
- A caption longer than the limit fails the build. `docs/hantar/BORANG.md` lists these files and
  captions; its test now reads the 3:2 set, in order, with exact captions.

## Consequences

- Every line on a 3:2 card is still a line of a committed log; no timing figures (test).
- Rendering both sets refreshed `docs/gallery/07-upstream-e2e.png`, which was older than the
  current `results/qnx/T3.log`.
- Back out: delete the `devpost` block and `docs/gallery/devpost/`; the 16:9 set is unchanged.
