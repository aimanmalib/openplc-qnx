# ADR 0052: One psutil patch for each QNX psutil package, picked at install

Status: accepted (12 Dec 2026). Revises ADR 0011 (one patch for the image's package).

## Context

ADR 0011 patches a private copy of the QNX `python3-psutil` package in the runtime venv with
`port/qnx/psutil-qnx.patch`, written against the image's package (source tag
`qnx-release-7.2.2-r1`). On 8 Dec 2026 qnx-ports/aports#951 moved the package to tag
`qnx-7.2.2_alpha3` (qnx-ports/psutil commit `5b4c8c0`, its PR #1). That tag fixes one of the five bugs
(the `self.self` AttributeError) and keeps the other four: `ppid()` reads the wrong key, `cpu_times()`
divides the index, `create_time()` returns nanoseconds, and a process that exits raises the wrong
error (`results/qnx/psutil-pick.log`, "alpha3: package as it is", 4 of 10).

The lines it changed are inside the hunks of `psutil-qnx.patch`, so on a system with the new package
the patch fails, the installer's psutil step stops, and OpenPLC does not install.

## Decision

- `port/qnx/psutil-qnx-alpha3.patch`: the same fixes on the alpha3 file. The code after it is the same
  as after `psutil-qnx.patch` on the older file (only comments differ;
  `tests/unit/test_psutil_patch_pick.py` compares the two without comments).
- `port/qnx/psutil-patch.sh` copies the installed package, tries each patch on a fresh copy (oldest
  base first) and keeps the first that applies. A fresh copy for each try, because toybox `patch` on
  QNX keeps the hunks that did apply when another fails. No patch applies: the copy is removed and the
  installer stops with a message, as before.
- The installer still runs its own psutil check after the patch, so a patch that applies but does not
  fix the package also stops the install.
- `scripts/qnx-psutil-pick.sh` checks this on the target: the image's package, and the same package
  with the alpha3 `_psqnx.py` (only that file differs between the two tags, so the compiled module is
  the same). The picker chose the right patch for each; both patched copies pass the same 8 of 10 probe
  checks.

## Consequences

- The two checks that stay FAIL (an exited process reported as `AccessDenied`) need the C part of the
  fix, which a Python-only venv copy cannot carry. They are in qnx-ports/psutil#2 with the Python part.
  The installer's check does not test them, and T3 passes with a copy that has the same two
  failures (`results/qnx/T3.md`, ADR 0011).
- When qnx-ports/psutil#2 is merged and the package moves to a tag that has it, the installer's check
  passes as installed and no patch is used. The two patches can then go.
- Undo: `git revert` this change; the installer then needs the image's package again.
