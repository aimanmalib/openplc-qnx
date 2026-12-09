# ADR 0028: The fourth judging criterion is labelled "Innovation"

- Status: accepted
- Date: 2026-12-09
- Revises: ADR 0026 (the label of the fourth criterion only)

## Context

ADR 0026 made the submission text follow the event rules. The README "For judges" table, the
"About the project" text for the form and two slides still wrote the fourth criterion under its full
official name. The event rules ask for nothing beyond the content of each criterion, and the material
reads more plainly with one short label per row.

## Decision

- The fourth criterion is labelled **Innovation**, the short form of its official name, in the README
  table, in `docs/hantar/HANTAR.md` and on the slides. It stays fourth, after Technological
  Implementation, Design and Potential Impact, so each row still maps to the criterion it answers.
- The paragraph under the label is unchanged: the resource manager at `/dev/openplc`, the
  fixed-priority channel, `slm`, `on -u` with abilities, and `ThreadCtl` run masks.
- `tests/unit/test_hantar.py` checks the short label and that the description names no tools.

## Consequences

- The form sheet is regenerated with `scripts/hantar-html.py` (ADR 0024) so the text pasted into the
  form matches this repository.
- The slides are regenerated from `deck/kandungan.json` by the deck generator, not edited by hand.
- Reverting is `git revert` of the commit, then regenerating the sheet and the slides.
