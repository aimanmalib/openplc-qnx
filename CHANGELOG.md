# Changelog

All notable changes to this port. The format follows [Keep a Changelog](https://keepachangelog.com/),
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.1] - 2026-12-15

The version to judge for the QNX Global Hackathon 2026. Upstream: OpenPLC Runtime `v4.3.2`. The code, the results,
the README and the slides are the same as in 1.1.0.

### Changed

- `docs/BUILD-LOG.md` records the last text and figure fixes in the side entries qnx-parity and twinslot-qnx.
- The GitHub Release carries the demo video and a `SHA256SUMS` file next to the slides.

## [1.1.0] - 2026-12-15

First version prepared for the judges of the QNX Global Hackathon 2026. Upstream: OpenPLC Runtime `v4.3.2`.

### Added

- Landing page hero (ADR 0063): the headline is the hog result, numbers read from `results/qnx/beban-trace.md`, and the first screen plays the hog recording from the QNX target with a Pause button. The replay page `docs/demo/` has an icon and a share card.

- Patch 0011 (ADR 0062): on QNX the EtherDOG leftover search reads `/proc/<pid>/exefile`, since QNX procfs has no `exe` link (`results/qnx/exefile-check.log`, 7 of 7 checks). Reported upstream as [openplc-runtime#306](https://github.com/Autonomy-Logic/openplc-runtime/issues/306); the aport carries it.

- Pages landing page with counts read from `results/`, a share card, and the tank page as a static replay of readings recorded on the QNX target (`docs/demo/`, ADR 0059).

- `demo/tank/tests/scan_stats.py` (ADR 0050, L3): the load test counts late scans before and under the 4 CPU hogs from
  the runtime's own scan counter and prints `late scans: N of M` (`results/qnx/beban-trace.log`: 0 of 1624, 0 of 5398;
  38 of 38 checks).
- `port/qnx/tests/fixed_priority.c` and `scripts/qnx-fixed-priority.sh` (ADR 0056): what `_NTO_CHF_FIXED_PRIORITY` does
  to the thread that receives, checked on the target (`results/qnx/fixed-priority.log`, 8 of 8). The resource manager
  skill in `docs/upstream/` now states that result.
- `port/qnx/psutil-patch.sh` and `port/qnx/psutil-qnx-alpha3.patch` (ADR 0052): qnx-ports/aports#951 moved the
  QNX python3-psutil package to tag `qnx-7.2.2_alpha3`, where `psutil-qnx.patch` no longer applies and the install
  stopped. The installer now tries each patch on a fresh copy and keeps the one that applies; checked on the
  target for both packages (`scripts/qnx-psutil-pick.sh`, `results/qnx/psutil-pick.log`) and by
  `tests/unit/test_psutil_patch_pick.py`.
- An `Upstream:` line in every port patch: issues Autonomy-Logic/openplc-runtime #298 to #305 for 0001, 0003–0006,
  0008, 0009 and 0010; 0002 and 0007 point to Zen-cronic's PRs #293 and #288. The README patch table and the
  submission text link them; `tests/unit/test_upstream_table.py` keeps the three in step.
- A social preview card at 1280 x 640 (`docs/gallery/social/`, ADR 0048) from the `social` block of
  `deck/gallery.json`; each count on it is checked against its committed log.
- A 3:2 image gallery for the submission form (`docs/gallery/devpost/`, ADR 0047): 8 cards at 1500 x 1000 from
  the `devpost` block of `deck/gallery.json`, with new cards for the scan watchdog, the advisor and the
  refused attacks; captions fit the form's limit.
- CPU hog above the web server (`scripts/qnx-cpuhog.sh`, `demo/tank/tests/cpu-hog.sh`, ADR 0045): one busy
  process per CPU at priority 12; the web server stops answering, the tank stays in its band and the watchdog
  does not trip. 25 of 25 checks on the target (`results/qnx/beban-cpu.log`).
- Heartbeat watchdog `openplc-wd` (`port/qnx/watchdog/`, ADR 0040): the `qnx_resmgr` plugin pulses it once per
  scan cycle; a core that stops scanning gets safe outputs (`tank.toml [watchdog]`), a `SIGKILL` and a restart.
  `slm` watches it; `openplc-ctl reload` applies a changed supervisor file. 17 of 17 checks on the target
  (`results/qnx/watchdog.log`, `scripts/qnx-watchdog.sh`).
- Upstream v4.4.0 tested next to the pinned v4.3.2: the same patches plus `patches/v4.4.0/` (QNX `sync`
  takes no operands), T3 21 of 21 (`results/qnx/T3-v4.4.0.md`, `scripts/qnx-upstream-next.sh`, ADR 0034).
  CI checks that the series applies to both tags.
- `scripts/qnx-nonroot.sh`: the runtime as a non-root user with four QNX abilities, tested case by case
  (`results/qnx/tanpa-root.log`, ADR 0025). The service still runs as root.

### Changed

- Slides: the last slide is "What's next", three steps from the README Upstream and Limitations sections; the deck
  stays at 11 slides (`docs/deck.pdf`, ADR 0067).
- Video: every link points at the published demo `Y_NB6oy-rJg` (135 s); `video/TERBIT.json` holds the same
  sha256 as `video/JANA.json`.
- Submission text: "About the project" in `docs/hantar/HANTAR.md` is the round 8 text, with "What's next" in place
  of "Challenges I ran into".
- Upstream table in the README: aports#983 approved, aports#984 updated on 15 December with the reviewer's two
  changes and in review.
- The `python3-pymodbus` aport runs the upstream suite in `check()`, from `test/`, as the review of
  qnx-ports/aports#984 asked (ADR 0066): 2043 passed, 5 skipped, 0 failed on the target.
- The `/dev/openplc` service thread runs at a fixed priority 20 (was 10), above ordinary processes such as the
  web server and below io-sock and the PLC task (ADR 0045). At 10 a busy process at 12 cut the tank's I/O.

- The service runs without root: `openplc-ctl` sets up as root, then starts the server as user 1100 with the
  four measured QNX abilities (`on -A ... -u`); `slm` still restarts it after `kill -9`. T3 21 of 21 and
  the `/dev/openplc` test pass this way (`results/qnx/tanpa-root.log`, ADR 0035). Modbus stays on port 502.
- Submission text, README and slides follow the event rules: no section on tools; a "QNX-specific"
  slide and paragraph instead (ADR 0026).

## [1.0.0] - 2026-12-01

First complete version, built for the QNX Global Hackathon 2026. Upstream: OpenPLC Runtime `v4.3.2`.

### Added

- Eight patches that build and run OpenPLC Runtime v4.3.2 natively on QNX 8.0 with clang (`patches/`).
- An installer that builds everything on the target from one settings file (`port/qnx/`).
- Service control with `openplc-ctl`, start at boot and restart after a crash under QNX's `slm`.
- The `qnx_resmgr` plugin: the PLC's inputs and outputs as files under `/dev/openplc`.
- The tank demo: a simulated tank, an IEC 61131-3 program, a web page in English and Malay.
- Test scripts for the target (T1 to T5) and their logs in `results/qnx/`.
- A codelab in English and Malay, with HTML pages under `docs/codelab/`.
- Three `aports` recipes built on the target with `abuild` (not yet sent upstream).
- `README.md`, `EVIDENCE.md` and community files (one tools note, removed later; ADR 0026).

### Fixed

- A REST STOP now stops the PLC when the program enables the Modbus server plugin. `qnx_resmgr` was the
  last row of `plugins.conf`, so its stop, which disarms the scan watchdog, came after `modbus_slave`'s;
  the watchdog tripped and the core restarted `RUNNING`. The installer lists `qnx_resmgr` first, also in an
  existing file (ADR 0046). 9 of 9 checks on the target, before and after `kill -9` of the REST server
  (`results/qnx/upload-selepas-kill.log`, `scripts/qnx-upload-after-kill.sh`).
- Target log headers no longer say `(working tree modified)` when the only change is the log being
  written, and the raw T1/T2 logs start with the QNX header like every other target log. The advisor, the compatibility matrix and the T1/T2 suites were run again against the
  service as user 1100 with the same results (`results/qnx/advisor-nonroot.log`, `compat.log`, `T1.md`, `T2.md`).
- After a `kill -9` of the REST server, a later program upload no longer stalls until
  `openplc-ctl restart`: patch 0009 keeps the logger from blocking the PLC core on a stalled socket
  (ADR 0032, `results/qnx/T3-after-kill.md`, `tests/host/log-stall.sh`).
