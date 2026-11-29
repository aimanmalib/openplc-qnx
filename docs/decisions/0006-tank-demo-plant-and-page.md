# ADR 0006: Tank demo plant simulator and web page

- Status: accepted
- Date: 2026-11-29

## Context

Slice P4 builds the tank demo around the program from ADR 0003 and the I/O producers from ADR 0004:
`plant.py` (simulation), `web.py` (one page), `tank.toml` (settings) and `teks.json` (page text, EN and BM).
Three points in the PRD needed a decision:

1. The PRD says the plant has a constant inflow and the pump takes water out. The program it specifies runs the
   pump below 300 and stops it above 800. With a draining pump that logic would empty the tank. The program wins:
   the tank drains at a constant rate and the pump fills it, as `demo/tank/README.md` already says.
2. The PRD words the page button as if it were a machine stop. The red-team list (P12, binding through PRD K0) bans that
   wording. The control is "Stop input (simulated)", it sets `%IX0.3`, and the page says what it does.
3. The PRD lets the page read the runtime state from `/api/status` or `/dev/openplc/status`. The REST API needs a
   login, and a password in a settings file is a secret in the repo.

## Decision

- Both programs take `--io devfs` (default, the qnx_resmgr files from slice P12) or `--io modbus`. One module,
  `tankio.py`, gives both paths the same five calls, so the plant and the page do not change between them.
- `--io modbus`: `plant.py` runs the plant's Modbus server (port 5020, ADR 0004) in the same process and reads the
  pump coil from the runtime's Modbus server (502). `web.py` reads level and stop input from the plant and pump and
  alarm from the runtime. The page sets the stop input by writing discrete input 3 on the plant (function code 5),
  which the PLC then polls. The Modbus code moved from `tests/e2e/modbus.py` to `demo/tank/modbus.py`, so the
  demo runs from its own folder on the target; T3 imports it from there and still runs it bare as its stub.
- Runtime status: `/dev/openplc/status` with devfs; with Modbus, the REST API, logging in with `OPENPLC_USER` and
  `OPENPLC_PASSWORD` from the environment. Without them the page shows "No answer" for the runtime row.
- Every number the page shows as a mark comes from `program.json`; every rate, port, path and poll interval from
  `tank.toml`; every word from `teks.json`. Tests check that `en` and `ms` have the same keys.
- Look: a control-room page after the high-performance HMI convention. Neutral greys, colour only for abnormal
  states (alarm red, held stop input amber), the tank drawn in SVG with the three marks, system fonts, no outside
  assets. Checked with Playwright at 1280 px (Chromium), iPhone 13 (WebKit) and 320 px (WebKit, both languages).
- `scripts/linux-tank.py` runs the demo on the Linux reference and writes `results/linux/tank-demo.md`. Every
  check reads the tank through `web.py`'s own API, so the page's data path is what is tested. The screenshot step
  uses Playwright for Python, a host tool; the demo itself stays standard library only.

## Consequences

- `tankio.py` uses `tomllib`, so the target needs Python 3.11 or newer. Slice P9 checks the QNX Python version;
  if it is older, the fallback is a JSON copy of the settings.
- The page has no login of its own: it is meant for a lab network or an SSH tunnel, like the guest ports in PRD K2.

## Rollback

Remove `demo/tank/{plant,web,tankio}.py`, `page.html`, `tank.toml`, `teks.json` and move `modbus.py` back to
`tests/e2e/` (three import lines in `t3.py`, `test_t3.py` and `linux-t3.sh`).
