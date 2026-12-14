# ADR 0063: The landing page opens on the hog run, played back in the first screen

Status: accepted (14 Dec 2026).
Overrides: ADR 0059, the line that sets the landing page in the grey control-panel world of the tank page
with a static screenshot as its hero.

## Context

The landing page opened with a general title ("An open-source PLC, running natively on QNX 8.0"), a static
screenshot, and the recorded replay one click away. The strongest result of the port, that four CPU hogs
starved the web server while the PLC ran 0 of 5398 scans late, sat in row six of a table. A reviewer who
reads only the first screen never saw it.

## Decision

- The headline is that result. Its two sentences live in `codelab/site/landing.json` as templates;
  every number in them and in the lede (hogs, their priority, the web server's and the PLC's priority,
  late scans, scans) is read from `results/qnx/beban-trace.md` with a pattern ("facts"). A pattern that
  stops matching stops the build, as the proof table already did.
- The first screen carries a small replay instrument (`codelab/site/landing-hud.js`, inlined by
  `scripts/landing.py`). It plays `docs/demo/data/hog.jsonl`, the same recording the full replay page plays
  (copied from `results/qnx/hog-record.jsonl` by `scripts/demo-static.py`), at the step and full scale of
  `demo/tank/tank.toml`: tank level, pump, PLC state and the web page's "no answer". It starts on its
  own, has a Pause button, stops while off screen, and with reduced motion shows the whole run paused.
  Readings are numbered, never timed.
- The page moves to a dark, opaque instrument world: Figtree for words, Geist Mono only for readings and
  counts, one signal colour for the main action and for the thing that failed. Both fonts are under the SIL
  OFL 1.1 and ship in `docs/fonts/` with their licence texts. No `filter` or `backdrop-filter` anywhere
  (animated blur crashes WebKit). Colours live only in `codelab/site/landing.css`; the canvas reads them
  from its custom properties.
- The real tank page appears below the test record in a desktop browser frame and a phone frame (the
  committed 3D screenshots), so the product is still seen as it is.
- The replay page `docs/demo/` gets an icon and an absolute share card (`replay_share` in
  `landing.json`, image at most 300 KB).
- `scripts/pages-shots.py` checks that the hero counter moves and that Pause holds it, in Chromium and
  WebKit, and that nothing is wider than a 390 px or 320 px screen.

## Consequences

The tank page and codelabs keep their light control-panel look; only the landing page changed world. To
undo: revert this commit and run `scripts/landing.py` and `scripts/demo-static.py`.
