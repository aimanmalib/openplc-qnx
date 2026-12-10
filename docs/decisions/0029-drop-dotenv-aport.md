# ADR 0029: Drop the python3-dotenv aport, it is upstream

- Status: accepted
- Date: 2026-12-10
- Revises: ADR 0016 (python3-dotenv only)

## Context

ADR 0016 added three aports: `python3-pyserial`, `python3-dotenv` and `python3-pymodbus`. On
7 Dec 2026 `qnx-ports/aports` merged #947, "python3-dotenv: new", by a QNX maintainer. It adds
`extra/python3-dotenv` at 1.2.4, the same version as my recipe. `python3-pyserial` and
`python3-pymodbus` are still not in the tree, and no pull request adds them (checked 10 Dec 2026).

## Decision

- Remove `aports/extra/python3-dotenv`. A second recipe for a package the tree already has is
  noise for reviewers.
- Keep `results/qnx/apk-python3-dotenv.log`: it is the 1 Dec build record and the evidence index
  still points at it. Keep the `python3-dotenv` check in `tests/apk/smoke.py`; it works on the
  upstream package too.
- `python3-pyserial` and `python3-pymodbus` stay as the pull-request candidates, one package per
  review, pyserial first.
- `scripts/qnx-aports.sh` lists packages from `aports/extra/` at HEAD, so it needs no change.

## Undo

`git revert` the commit that removed the directory.
