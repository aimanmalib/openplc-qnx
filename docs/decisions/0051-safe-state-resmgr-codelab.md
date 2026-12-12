# ADR 0051: A one-hour codelab in C: a safe-state output as a resource manager

Status: accepted (12 Dec 2026)

## Context

The first codelab installs and runs the PLC; the resource manager in it is read, and one handler is
changed. Judges asked for a codelab that teaches a QNX mechanism from an empty file, in about an hour.
A PLC output that falls to a safe state when its controller stops is the rule a PLC exists for, and it
uses three QNX parts the port already depends on: a resource manager, a check in `io_open`, and a
timer pulse in the same dispatch loop.

## Decision

- `codelab/en/resmgr-safe-state.md` and `codelab/ms/resmgr-safe-state.md`: 11 steps, 60 minutes, in
  the claat format of the first codelab. The Malay page has byte-for-byte the same code blocks.
- One source file, `codelab/src/safe-state/safeout.c`. The page shows it in order, one part per step,
  and `tests/unit/test_codelab_safe.py` checks that the page's `c` blocks joined are the file. Options
  (`-u` owner, `-t` heartbeat seconds) switch on each feature, so the file is built once and each
  step runs it differently, instead of three copies of the file.
- The owner check is in `io_open`, not in the mode bits: mode bits do not stop root, and the first
  codelab's `/dev/openplc` makes the same choice. A trip latches: `1` is refused with `EBUSY` until
  the owner writes `reset`.
- The test runs the page, not a copy of it: `scripts/qnx-codelab-safe.sh` emits the shell blocks with
  `scripts/codelab-arahan.py` (ADR 0008), runs them as root on the target, and
  `scripts/codelab-expect.py` checks each step's output against
  `codelab/en/resmgr-safe-state.expect.json` (regular expressions, in order). The log has PASS or
  FAIL per step and no timings.
- The structure follows the safe-output example of QNX-PLC (MIT); the code is written for this
  codelab and the page credits it.

## Consequences

- A wrong command or a changed output on the page fails `results/qnx/codelab-safe.log`.
- The work folder is `/tmp/safe-state`, so commands run as `qnxuser` can enter it; it is gone after a
  reboot, which suits a lab.
- Not done: a pull request of this codelab to `qnx/codelabs` (P11 covers the first codelab only;
  a second PR needs the same owner flag).
