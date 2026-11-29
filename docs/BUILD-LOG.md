# Build log

One line per work slice, newest last. Dates are UTC.

- 2026-11-29 P0 repository base: GPL-3.0 LICENSE, NOTICE, `UPSTREAM` pin (v4.3.2, commit 9fb5e1a2), fetch/apply/target-check scripts with unit tests, ADR 0001.
- 2026-11-29 P0 fix: untracked generated Python bytecode, ignored `__pycache__/` and `*.py[cod]`, added a hygiene test that fails on tracked bytecode.
- 2026-11-29 P1 Linux reference baseline: Docker image with upstream test dependencies, `scripts/linux-reference.sh` + `scripts/testreport.py` (unit tested), `results/linux/T1.md` and `T2.md` at v4.3.2, ADR 0002.
- 2026-11-29 P2a tank program: `demo/tank/program.json` as single source, generator for ST, an Editor v4 ST project and a PLCopen XML ladder; unit tests run both against the PRD logic; ADR 0003.
- 2026-11-29 P2b Editor payload: `scripts/editor-build.sh` drives the Editor 4.3.5 AppImage headless (Xvfb + Playwright over CDP) to build `demo/tank/payload/program.zip` + `MANIFEST.txt`; the Editor demanded producers for located I/O, so the project now declares the plant as a Modbus TCP remote device and enables the Modbus server (ADR 0004); `scripts/linux-run-payload.sh` uploaded it to runtime v4.3.2 in a Linux container: compile SUCCESS, RUNNING for 60 s (`results/linux/tank-running.log`).
- 2026-11-29 P3 T3 end-to-end: stdlib Modbus client + plant stub, debug WebSocket client (Socket.IO over RFC 6455) and `tests/e2e/t3.py` (user, JWT, upload, compile, start, Modbus read/write, debug read/force, stop then start from initial values); `scripts/linux-t3.sh` + `scripts/t3report.py` write `results/linux/T3.md`; REST helpers shared in `scripts/rtclient.py`; ADR 0005.
- 2026-11-29 P4 tank demo: `plant.py` (constant drain, pump fills) and `web.py` (one SVG page, EN/BM from `teks.json`, simulated stop input) over `--io modbus` or `--io devfs` through `tankio.py`; settings in `tank.toml`; Modbus code moved to `demo/tank/modbus.py`; `scripts/linux-tank.py` checks the whole loop through the page API and writes `results/linux/tank-demo.md`; screenshots at 1280 px and iPhone 13; `docs/hantar/RAKAM-EDITOR.md` for the owner; ADR 0006.
