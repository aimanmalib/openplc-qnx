# Build log

One line per work slice, newest last. Dates are UTC.

- 2026-11-29 P0 repository base: GPL-3.0 LICENSE, NOTICE, `UPSTREAM` pin (v4.3.2, commit 9fb5e1a2), fetch/apply/target-check scripts with unit tests, ADR 0001.
- 2026-11-29 P0 fix: untracked generated Python bytecode, ignored `__pycache__/` and `*.py[cod]`, added a hygiene test that fails on tracked bytecode.
- 2026-11-29 P1 Linux reference baseline: Docker image with upstream test dependencies, `scripts/linux-reference.sh` + `scripts/testreport.py` (unit tested), `results/linux/T1.md` and `T2.md` at v4.3.2, ADR 0002.
- 2026-11-29 P2a tank program: `demo/tank/program.json` as single source, generator for ST, an Editor v4 ST project and a PLCopen XML ladder; unit tests run both against the PRD logic; ADR 0003.
