# ADR 0021: The Malay codelab shares the English commands and screenshot

- Status: accepted
- Date: 2026-12-01

## Context

PRD 4.10 asks for a full Malay codelab for university students, with English technical terms kept on first
mention next to a Malay equivalent (`codelab/ms/ISTILAH.md`). T5 (ADR 0020) runs only the English commands
on a fresh image. A second copy of the commands that nobody runs would drift.

## Decision

- `codelab/ms/run-openplc-on-qnx.md` is written in Malay; every code block is the same as in the English page,
  byte for byte, and `tests/unit/test_codelab_ms.py` fails when they differ, or when the step durations or the
  number of "What you should see" sections differ. So T5 covers the Malay commands too. The Malay page has no
  T5 markers.
- English terms are set in italics on first mention. `scripts/codelab-html.py` now renders `*text*` as `<em>`.
- The Malay page shows the English page's screenshot (`../en/img/tank-on-qnx.png`): the tank page itself has
  a language switch, and one image cannot go stale twice.
- The footer sentence moved into the per-language labels in `site.json` (`built_for`), so the Malay page has no
  English footer. Both pages link each other (`hreflang`), and `docs/index.html` lists both.
- This replaces the last line of ADR 0019 (the Malay page is no longer skipped).

## Consequences

- Changing a command means editing the English page, then copying the block into the Malay page; the unit test
  catches a forgotten copy.
- Undo: delete `codelab/ms/`, `docs/codelab/ms/`, the test, and run `scripts/codelab-html.py` again.
