# ADR 0066: The python3-pymodbus aport runs the upstream suite in check()

Status: accepted (15 Dec 2026). Replaces the `options="!check"` part of ADR 0016.

## Context

The review of qnx-ports/aports#984 (14 Dec 2026) asked for two changes: run pytest from `test/`, where
`examples/helper.py` finds the TLS test certificates, and name every pytest plugin the suite uses in
`checkdepends`. With both, the reviewer's run passes and `check()` can be on. Two of the plugins are open
pull requests of the same reviewer: #819 (pytest-asyncio) and #995 (pytest-aiohttp).

## Decision

- The recipe takes both changes and drops `options="!check"`. The package waits for #819 and #995.
- `scripts/qnx-pymodbus-suite.sh` runs the recipe's own `check()` through `abuild`. Plugins the QNX
  repository does not have yet come from pip, in a directory that is deleted afterwards.
- My target has Python 3.14.0, where asyncio gets -1 for `SC_IOV_MAX` and writes of several buffers fail.
  That failed 26 simulator API tests. `core/python3` 3.14.11 has the fix (#993). The script sets the same
  limit, 16, for the run and says so in the log. I did not change Python on the target, because other work
  uses it.
- `scripts/qnx-aports.sh` builds without `check()` when a `checkdepends` is missing, and names it in the log.

## Result

2043 passed, 5 skipped, 0 failed (`results/qnx/apk-python3-pymodbus-suite.log`). The run of 12 December had
3 failures: port 502 was in use, aiohttp was missing, and one UDP test timed out. All three pass now. I did
not find out why the UDP test timed out that day.

## Rollback

Revert the commit and push the earlier recipe to the pull request branch.
