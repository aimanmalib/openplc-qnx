# ADR 0062: The EtherDOG leftover search reads /proc/<pid>/exefile on QNX

Status: accepted (14 Dec 2026).
Overrides: ADR 0012, the line "The EtherDOG leftover search is not patched" and its open-work note.

## Context

`_processes_running()` in `webserver/etherdog_manager.py` finds a leftover EtherDOG from a crashed
runtime by reading the `/proc/<pid>/exe` link of every process. QNX procfs has no such link. It has
`/proc/<pid>/exefile`, a regular file that holds the executable path with a trailing NUL, readable by
the process owner and root (checked on the target). On QNX every `readlink()` failed, so a leftover was
never found. ADR 0012 left this as a port gap because EtherCAT is off on QNX.

The upstream test `test_leftover_etherdog_is_killed` also fails on the QSTI for a second reason. It
copies `sleep` under another name. On this image `sleep` is the toybox multi-call binary, which picks
the command from its own name, so the copy exits at once ("toybox: Unknown command") and leaves a
zombie whose `exefile` reads `(Zombie)`. No search can find it.

## Decision

- Patch 0011 (`patches/`, also in `aports/extra/openplc-runtime/`) adds `_executable(entry)`. On QNX it
  reads `exefile` and cuts it at the first NUL; elsewhere it calls `readlink(exe)` as before. An entry
  that cannot be read is skipped, as before. Linux and Windows are unchanged. The series applies to
  v4.3.2, v4.4.0 and v4.4.1.
- `scripts/qnx-exefile-check.sh` runs the test's steps on the target with a single-purpose binary (a copy
  of the `python3.14` launcher): the copy runs, `exe` is absent, `exefile` holds its path, the upstream
  readlink search finds nothing, the patched search finds exactly the copy, `_kill_leftovers()` stops it,
  and a copy of `sleep` exits at once. Output: `results/qnx/exefile-check.log` (PASS or FAIL per check
  and a count, no times).
- The upstream test is not changed. Its rule in `port/qnx/test-exceptions.json` moves from `port gap`
  to `platform difference`, with the toybox reason and a pointer to the check log.
- The upstream report is drafted, not opened, until the owner's flag allows it. Until then the patch's
  `Upstream:` line points at the code line on v4.4.1 and says the issue is not opened yet.

## Consequences

- T2 on QNX keeps the same count while the fixture copies `sleep`; the difference from Linux is now one
  platform fact of the image, not a port gap.
- If an issue is opened, the patch header changes and the aport checksum with it
  (`tests/unit/test_aports.py`).
- Rollback: delete patch 0011 from `patches/` and the aport (source and checksum lines), restore the
  rule's `port gap` text, and remove the check script and its log.
