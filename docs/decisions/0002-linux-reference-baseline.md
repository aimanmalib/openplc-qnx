# ADR 0002: How the Linux reference baseline runs the upstream tests

- Status: accepted
- Date: 2026-11-29

## Context

Before porting, I need to know which upstream tests already fail on Linux at the pinned commit, so a
failure on QNX can be called a port bug or an existing upstream one. The plan names
`tests/host/run.sh` (T1) and `scripts/run-pytest.sh` without `tests/integration` and without disabled
plugin suites (T2). Running `scripts/run-pytest.sh` as is does not fit that: it stops after three
failures (`--maxfail=3` in `pytest.ini`), installs only some plugin requirements (upstream CI notes
this causes collection errors), creates a virtualenv inside the tree and needs network access.

## Decision

- `scripts/linux-reference.sh` builds a local image `openplc-qnx-rujukan` from
  `tests/linux-reference/Dockerfile` (`python:3.12-slim`, gcc/g++, every upstream and plugin
  `requirements.txt` at the pinned commit, as upstream CI installs them). No QNX software is involved.
- The pinned tree is streamed in with `git archive` to a tmpfs. The container runs without network,
  as the calling user, and is removed with `docker rm -fv` when the script exits.
- T1 runs `tests/host/run.sh` unchanged.
- T2 runs the same two trees as `scripts/run-pytest.sh` (`tests/pytest` and
  `core/src/drivers/plugins/python`), in separate pytest sessions, with `-o addopts=` so every failure is
  listed, `--continue-on-collection-errors`, and a per-test timeout (`pytest-timeout`, the only
  addition). Selection lives in `tests/linux-reference/suites.conf`; the OPC-UA suites are ignored
  because OPC-UA is disabled in the QNX configuration.
- `scripts/testreport.py` (stdlib) turns the raw output into `results/linux/T1.md` and `T2.md`. The
  same script will format the QNX logs.
- The script refuses to run below 20 GB free disk (`REF_MIN_FREE_GB`).

## Consequences

- The Linux reports are a baseline for triage, not published comparison material.
- The modbus suites that upstream CI already excludes as red show up as failures here too; they are
  recorded as upstream baseline, not hidden.
- Changing the selection means editing `suites.conf` and rerunning the script.
