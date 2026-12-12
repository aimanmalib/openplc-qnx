# ADR 0059: A landing page and a recorded replay of the tank on GitHub Pages

Status: accepted (12 Dec 2026).

## Context

GitHub Pages serves `docs/` for this repository. Until now `docs/index.html` was a list of the two
codelabs, written by `scripts/codelab-html.py`. Judges who open the site saw no demo, no proof and no
share card. The tank page (`demo/tank/page.html`) only works against `demo/tank/web.py` on the QNX
target. QNX may not run on a server or in the cloud (QDL 4.2.6), and its timing may not be published
(QDL 4.6(i)). So the hosted demo can only be static files, and a recording can only hold values.

## Decision

- `docs/index.html` is a landing page written by `scripts/landing.py`. Its words and links come from
  `codelab/site/landing.json` and its style from `codelab/site/landing.css`. It uses the same grey
  control-panel colours and Barlow Semi Condensed headings as the tank page and the codelabs. Each count
  in the "Tested on the QNX target" table is read from the named results file with a pattern. A pattern
  that no longer matches stops the build. The video id and length come from `video/TERBIT.json`. The share
  card is `docs/img/og.png` (1200×630, under 300 KB), with absolute `og:image` and `twitter:card`.
  `codelab-html.py` no longer writes the index.
- `docs/demo/` is the tank page in replay mode, written by `scripts/demo-static.py`. It is the same
  `page.html`, with the text and settings that `web.py` puts in, plus `demo/tank/replay.js`. The replay
  script sets `window.TANK_SOURCE`, and when that source is there the page reads it in place of
  `/api/tank`: one recorded reading per step, numbered, looping. The stop button is disabled, and fields
  that a recording lacks read "Not in this recording". The live page is unchanged: without the replay
  script, `SOURCE` is null and the `/api` path runs as before. That path stays in the copied page
  but is never reached.
- Two recordings (`demo/tank/tank.toml [replay]`):
  - `normal`: the tank page on the target, 120 readings, with the stop input held for part of the run.
    `scripts/qnx-demo-record.sh` writes it, using `scripts/demo-record.py`. It keeps values only (no
    clock, no advisor age, no watchdog trip counter) and checks six things about the run.
  - `hog`: the 40 readings `scripts/qnx-cpuhog.sh` already recorded under the CPU hog
    (`results/qnx/hog-record.jsonl`). The web server got no CPU, so there is no stop input, watchdog or
    advisor in those readings, and the page says so.
- The scripts the replay loads are copied byte for byte to `docs/demo/dist/` as build output.
  `--check` fails when a copy differs from its source.
- `scripts/pages-shots.py` serves `docs/` locally, presses the replay controls (the link from the
  landing page, CPU hog run, Normal run, 3D view, Pause) and captures Chromium at 1440 px and WebKit with
  the iPhone 13 profile. It also checks that neither page is wider than a 320 px screen.

## Consequences

- A change to a results file, a codelab title or the video id makes `landing.py --check` fail until
  the page is written again (`tests/unit/test_pages_site.py`).
- A change to `page.html`, `teks.json`, `tank.toml` or the 3D scripts makes `demo-static.py --check`
  fail until `docs/demo/` is written again.
- A recording with any time field is refused by the build and by the node tests.
- `hantar.json demo.url` and the form's "Try it out" link wait for the public URL to answer 200
  (slice L5b).

Revert: `git revert` the L8 commits. `codelab-html.py` before them wrote the old index.
