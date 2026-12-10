# ADR 0016: Three Python leaf packages as QNX aports (stretch R1)

- Status: accepted
- Date: 2026-12-01
- Revised by ADR 0029 (python3-dotenv dropped: it is upstream in qnx-ports/aports#947).

## Context

Stretch goal R1 (PRD section 3) asks for at most three leaf packages the runtime needs that the
QNX apk repositories lack, built with the `qnx-apk-packaging` workflow on the target, with no
pull request opened (K5: anything public waits for the owner). On the target (QNX 8.0.5 `core`
and `extra`) and in `qnx-ports/aports` (30 Nov 2026) none of `pyserial`, `python-dotenv` or
`pymodbus` exists, and no pull request adds them. The runtime installs all three with pip into
its own venvs, so these packages do not change how the port runs.

## Decision

- `aports/extra/<pkgname>/APKBUILD` in the `qnx-ports/aports` layout, at the latest upstream
  release. pyserial and python-dotenv start from their Alpine aports and keep Alpine logic; the
  only changes are QNX names (`py3-*` to `python3-*`) and no `-pyc` subpackage (none in the QNX
  tree). pymodbus has no Alpine aport and is new.
- pyserial gets one QNX patch, found by the smoke test: `serial.tools.list_ports` had no branch
  for `sys.platform == "qnx8"` and raised `ImportError`; the patch lists `/dev/ser[0-9]*`.
- pymodbus ships `options="!check"` because `pytest-asyncio` and `pytest-timeout` are not
  packaged for QNX. The suite still runs against the installed package through
  `scripts/qnx-pymodbus-suite.sh` (throwaway venv, pip adds only those two tools). Each failure
  is explained in `aports/README.md`; the UDP round-trip failure stays open, not skipped.
- `scripts/qnx-aports.sh` runs the skill's validation gate per package on the target and
  removes the installed packages afterwards. Logs: `results/qnx/apk-*.log`.
- `# Maintainer:` stays empty: no packager identity is configured, and the name on a
  contribution is the owner's call when the owner opens one.

## Rejected

- Packaging pymodbus 3.11.2 (the runtime's pin): the skill asks for the latest stable release, and
  the runtime keeps using its own venv either way.
- A `python3-pymodbus-serial` meta subpackage: nothing needs it; dropped in the review-reduction pass.
- R4 (core without root) in the same slice: left for a later slice before the feature freeze.

## Undo

Delete `aports/`, `scripts/qnx-aports.sh`, `scripts/qnx-pymodbus-suite.sh`, `tests/apk/` and the
`results/qnx/apk-*.log` files. Nothing else in the port depends on them.
