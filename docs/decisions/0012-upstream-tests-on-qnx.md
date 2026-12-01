# ADR 0012: Run the upstream T1 and T2 suites on the QNX target

- Status: accepted
- Date: 2026-12-01

## Context

PRD 4.6 asks for the upstream host C++ tests (T1, `tests/host/run.sh`) and pytest suites (T2) on the
port, with the same selection as the Linux reference (ADR 0002), at least 90 % of the applicable tests
passing, and a reason for every failure. The first run on the QSTI showed:

- The runtime venv has no `pymodbus`, `pytest-asyncio` or `pytest-timeout`; the plugin venvs have some of
  them, but each plugin has its own venv.
- Nine tests failed with `AttributeError: module 'psutil._psutil_qnx' has no attribute 'proc_is_zombie'`.
  On QNX a `/proc/<pid>` read for a process that has gone raises `ESRCH`. The QNX psutil port then calls a
  function its C module does not have, so `process_iter()` ends with an exception the runtime manager does
  not catch. This is a port bug: it can stop the REST server at start-up.
- `os.symlink()` under `/tmp` returns `ENOSYS`. On the QSTI `/tmp` is a link to `/data/var/tmp`; creating
  a symlink through that link fails, while the same call on `/data/var/tmp` works.
- `_processes_running()` in the EtherDOG manager reads the `/proc/<pid>/exe` link. QNX procfs has
  `/proc/<pid>/exefile` instead, so the leftover search finds nothing.

## Decision

- `scripts/run-tests-qnx.sh` runs both suites with the runtime venv's `python3`, so the tests see the same
  packages as the service, including the patched psutil. The enabled plugins' `requirements.txt` and the
  test extras in `OPENPLC_TEST_PIP_EXTRA` (`port/qnx/openplc-qnx.conf`) go into a scratch directory on
  `PYTHONPATH` for each run. The installed runtime is not changed.
- `port/qnx/psutil-qnx.patch` treats `ESRCH` as `NoSuchProcess` when the C module has no
  `proc_is_zombie()`. The installer's psutil check fakes that case, so an older patched copy is replaced.
- The symlink test is listed as a platform difference. Its fixture fixes `dir="/tmp"`, so pointing
  `TMPDIR` at the physical path does not reach it (tried on the target, same `ENOSYS`). Upstream code is
  not patched for it: the runtime does not create symlinks under `/tmp`.
- The EtherDOG leftover search is not patched: EtherCAT is disabled on QNX. The failing test is listed as
  a port gap.
- `scripts/testreport.py --exceptions port/qnx/test-exceptions.json` matches every failure to a reviewed
  rule: `upstream baseline` (the same test fails in the Linux reference), `platform difference` or
  `port gap`. Failures with no rule and rules that match nothing are printed in the report. A port bug is
  fixed, not listed.

## Consequences

- `results/qnx/T1.md` and `T2.md` are generated from the raw output in `results/qnx/tests/`; edit the
  rules, then `scripts/run-tests-qnx.sh --report-only`.
- Patching the EtherDOG manager for `/proc/<pid>/exefile` is open work if EtherCAT is ever enabled on QNX.
- Rollback: drop `--exceptions` from `run-tests-qnx.sh` and the reports list raw failures only.
