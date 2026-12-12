# ADR 0055: The form text uses the full fourth criterion and leads with the CPU hog run

- Status: accepted
- Date: 2026-12-12
- Revises: ADR 0028 (the label of the fourth criterion)

## Context

ADR 0028 shortened the fourth judging criterion to "Innovation" in the form text and on the slides.
Its official name is "Innovation & AI Creativity", and the README "For judges" table already used it.
Since then the entry has an advisor (ADR 0031): a separate process, under its own user, that explains
the tank and cannot write an output. That is the part of this entry the "AI" half of the criterion
asks about, and a short label hides it.

The strongest evidence for running a PLC on a real-time OS was also missing from the form text: with
4 CPU hogs above the REST server, the REST server stops answering and the PLC keeps scanning
(`results/qnx/beban-trace.log`, ADR 0050). The description sits at the 900-word limit.

## Decision

- The fourth criterion is labelled **Innovation & AI Creativity** in `docs/hantar/HANTAR.md` and on
  the slides (`deck/kandungan.json`), as in the README.
- Its paragraph keeps the QNX mechanisms and adds the advisor: outside the control loop, its own
  user, cannot write an output, the PLC never waits for it. "AI" appears nowhere else in the
  description, and no tool is named.
- "Who it is for" opens the tested list with the hog run. Every number in that bullet is a line in
  `results/qnx/beban-trace.log`; `tests/unit/test_hantar.py` reads the log and checks each one.
- To stay under 900 words: "What I learned" and "What's next" are dropped (the form does not require
  them), "Upstream" is one paragraph, the advisor sentence moves from "What it does" to the criterion
  paragraph, and the licence line in "Limitations" says what is left out instead of why.
- The deck slide that quoted "Industry 5.0" now ends at "as an elective", as the README does, so every
  number on a slide is still in a source file.

## Consequences

- The form sheet is regenerated with `scripts/hantar-html.py` (ADR 0024) and the slides with the deck
  generator.
- When the load log is regenerated, the test fails until the bullet carries the new numbers.
- Reverting is `git revert` of the commit, then regenerating the sheet and the slides.
