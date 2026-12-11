# ADR 0037: The tank page shows the advisor through a state file outside /dev/openplc

- Status: accepted
- Date: 2026-12-11
- Extends: ADR 0031 (the advisor stays a separate process that only reads `/dev/openplc`)

## Context

ADR 0031 put the tank advisor outside the PLC loop and showed its sentences in a terminal log. An operator
looks at the tank page, not at a terminal, and the judges' criterion "Innovation & AI Creativity" asks to
see the advisor next to the plant it explains. The page (`demo/tank/web.py`) and the advisor run as
different users: the page as root, the advisor as `OPENPLC_ADVISOR_ID` with no abilities.

## Decision

- **One file, written by the advisor, read by the page.** Each look is written to
  `tank.toml [advisor].state_file` (`/tmp/openplc-advisor.json`): the message key, the sentence in each
  language, and whether rules or the model worded it. The advisor writes a new file next to it and renames
  it, so the page never reads half a record. This is the advisor's only write.
- **Never inside the devfs root.** `advisor.py` refuses a state file under `[devfs].root` and exits 2. A
  test records every `open` while the advisor runs in both modes and finds no write-mode open under the
  devfs root.
- **The page does not trust the file.** `web.py` reads it on each `/api/tank` request, cuts each sentence
  to 600 characters, maps any unknown source to "rule", and shows nothing when the file is missing, does
  not parse, or is older than `stale_s` (12 s, a little over two missed looks at `interval_s` 5). Then the
  panel says the advisor is not running and that the PLC runs the tank without it. The page sets the text
  with `textContent`, never as HTML.
- **Colour follows the high-performance HMI rule of the page.** Grey when the advisor reports a normal
  state, amber when it asks for a check (`check_keys`), red only for the alarm (`alarm_keys`), a dashed
  outline when no advisor runs. The key lists are in `tank.toml`, and a test checks that each key is a
  real advisor message.
- **Why not a socket or a QNX message channel?** A file needs no new server in the advisor, keeps the
  advisor killable at any time with no client left waiting, and works the same on Linux for the host tests.
  The page already polls `/api/tank` every `poll_ms`.

## Evidence

`tests/unit/test_advisor.py` (open recording, refusal inside the devfs root, atomic replace),
`tests/unit/test_tank_demo.py` (fresh, stale, broken and oversized state files; tone keys).
`scripts/qnx-video-takes.sh` → `results/qnx/video-takes.log`: on the QNX target the page API carries the
advisor's sentence in English and Malay while it runs as the advisor user, its write opens are refused on
camera, and after `kill -9` of the advisor the page API reads "advisor not running" while the PLC stays
`RUNNING`.

## Consequences

- Undo: drop `[advisor]` from `tank.toml`, the panel from `page.html`, `advisor_state` from `web.py` and
  `publish` from `advisor.py`; the advisor still prints its looks.
- A stale file from an earlier run owned by another user cannot be replaced in a sticky `/tmp`: the advisor
  prints "state file: not written" and keeps explaining on stdout; the panel says it is not running.
- Educational prototype, not for controlling real machinery.
