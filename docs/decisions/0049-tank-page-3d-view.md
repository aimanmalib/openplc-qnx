# ADR 0049: Tank page 3D view of the plant, next to the 2D drawing

- Status: accepted
- Date: 2026-12-12
- Extends: ADR 0006 (tank page), ADR 0042 (ISA-101 manner)

## Context

The tank page draws the plant as a flat SVG: a tank, a pump and a pipe. It reads well, but it does not
look like a plant, and the judges' round 4 notes asked for a 3D view of the process. The page is served
by `web.py` on the QNX target, so it loads nothing from outside, and it is also read on phones, so it
must work in WebKit on an iPhone.

## Decision

1. **three.js, vendored.** `demo/tank/vendor/three-hmi.min.js` is a minified build of only the three.js
   0.187.0 parts that `hmi3d.js` uses (MIT; `NOTICE.md`). `scripts/vendor-three.sh` rebuilds it from
   the npm package after checking npm's integrity value, and `--check` confirms the committed file is
   the same bytes as a fresh build. The script also writes `demo/tank/vendor/SUMBER.json` (upstream repo,
   tag `r187`, its commit, SPDX `MIT`, sha256 of each file) next to the upstream `LICENSE`, the pin record
   the repo's vendor check reads. `web.py` serves three fixed files (`STATIC`) and no path from the
   request.
2. **The page stays the page.** `page.html` keeps its 2D drawing and all its logic. `hmi3d.js` is a
   separate ES module: it listens for the page's `tank:render` event and draws. Without JavaScript
   modules or without WebGL, the 2D/3D switch stays hidden and the page is the 2D page it was.
3. **Same manner as the rest of the page (ADR 0042).** Grey steel, grey pipes, the liquid in the same
   blue as the 2D drawing. Colour only for an abnormal state: the tank rims take the alarm colour in
   high level alarm, the pump while the watchdog holds the outputs safe. An alarm nobody has
   acknowledged on the page blinks; the blink is a colour turning on and off, never a blur, so it
   does not trip the WebKit crash seen with animated filters. The level marks are rings at the PLC's
   thresholds (from `program.json`), the alarm ring in the alarm colour.
4. **Frames only when needed.** One frame per state change; more only while the pump impeller turns,
   an alarm blinks or the visitor drags. With reduced motion the impeller is still; the blink stays,
   since it carries the alarm state.
5. **Settings and text outside the code.** Sizes, camera, speeds and the default view are in
   `tank.toml [hmi3d]`; the labels and the canvas's text alternative are `teks.json view3d_*` in
   English and Malay. Labels are page text placed over the canvas, kept inside the view's edges.
6. **Tests without a GPU.** `hmi3d-state.js` turns one `/api/tank` answer into what the scene shows; it
   has no three.js import, so `demo/tank/tests/hmi3d-state.test.mjs` runs under `node --test`
   (`tests/unit/test_tank_3d.py` runs it when node is installed). The Python test also checks every
   `THREE.x` the view uses is in the bundle and every `C3.x` it reads is in `tank.toml`.

## Consequences

- The default view on a first visit is 3D (`default_view`); the page remembers the visitor's choice.
  The codelab screenshots keep the 2D drawing: `scripts/tank-shots.py` captures both views.
- The vendored file is about 540 KB. The page loads it once per visit from the target.
- Undo: set `default_view = "2d"`, or drop the `<script type="module">` line from `page.html`.
