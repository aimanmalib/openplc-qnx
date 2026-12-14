# ADR 0061: One script recounts every quoted number from results/

Status: accepted (14 Dec 2026).

## Context

The README, the submission text, the slides and the landing page quote the same counts: T3 21 of 21,
C++ 6 of 6, pytest 466 of 489 with Linux 468 of the same 489, 34 of 34 attacks refused, watchdog 17
of 17, 0 of 5398 late scans under four CPU hogs, 8 of 11 public programs. They were kept in step by
hand. A judge who reruns a count should get the number the text shows, and a stale count should fail
before anyone reads it.

## Decision

- `scripts/verify-numbers.py` (standard library only) reads each count from its results file with the
  pattern named in `scripts/verify-numbers.json`. The table lives in that file, not in the code.
- It then finds every "n of M", "n/M" and "n of the same M" for each tracked total M in the surfaces a
  reader sees: `README.md`, `docs/hantar/HANTAR.md`, `deck/kandungan.json`,
  `codelab/site/landing.json` and the generated `docs/index.html`. Thousands separators are accepted.
- Two counts share the total 489. A quote whose preceding text on the same line, within 200 characters
  and after any earlier quote of 489, says "Linux" or "the same" is checked against
  `results/linux/T2.md`; any other quote is checked against `results/qnx/T2.md`.
- Exit 1 lists every quote that differs and every metric missing from the README. Exit 2 means a
  pattern no longer matches its file: the source changed, and the table must be updated with it.
- CI runs it on every push (`ci.yml`, host only, no target). The README links it in its first lines.

## Consequences

- Another fact that uses a tracked total in full form, such as "21 of 21 on v4.4.1", is held to the
  same count. If the end-to-end count ever drops, those lines fail too, and that is intended.
- A new public count needs one row in `scripts/verify-numbers.json`.
- Undo: revert the commit; nothing else reads the script.
