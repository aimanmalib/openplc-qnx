# ADR 0019: Codelab HTML pages are generated from the Markdown in the repository

- Status: accepted
- Date: 2026-12-01

## Context

PRD 4.10 asks for the English codelab as an HTML page under `docs/codelab/en/` and a `docs/index.html`
for GitHub Pages once the owner makes the repository public. The `qnx/codelabs` site builds its pages
with its own Node.js generator and templates. The repository must not carry QNX files or templates
(PRD 0), and the codelab Markdown is also the source of the T5 test script (ADR 0008), so the page a
reader sees has to come from the same file that T5 runs.

## Decision

- `scripts/codelab-html.py` (standard library only) turns each page listed in `codelab/site/site.json` into
  one self-contained HTML file, plus `docs/index.html`. It understands only the Markdown the codelab uses
  and drops HTML comments, so the T5 markers never reach the page. Links must be `http(s)`, `#` or plain
  relative paths; images must be files next to the output page.
- Words (labels, disclaimer, index text, the "What you should see" heading that becomes a highlighted box)
  and page paths live in `site.json`, with English and Malay labels; the look lives in `codelab/site/codelab.css`,
  which is inlined. The palette is the tank page's (control-panel grey, steel blue). Headings use Barlow
  Semi Condensed Bold (SIL OFL 1.1, self-hosted in `docs/codelab/fonts/`, see NOTICE.md). The step list is a
  sticky side rail on wide screens and folds into a `<details>` on screens up to 860 px.
- The generated HTML is committed. `codelab-html.py --check` and a unit test fail when it is older than its
  sources. `scripts/codelab-shots.py` checks the pages at 1280 px (Chromium), iPhone 13 and 320 px (WebKit):
  no sideways scroll, the step list folded on phones and opening on tap.
- Screenshots come from runs on the QNX guest: `scripts/qnx-tank-shots.sh` runs the tank page there and
  captures it through an SSH tunnel (`results/qnx/tank-shots.log`). That capture used `--io modbus`; the page
  looks the same with `--io devfs`.
- A Malay source that does not exist yet (slice P19) is skipped with a note, and no language link is drawn.

## Consequences

- Changing the codelab means editing the Markdown, then running `scripts/codelab-html.py`; the unit test
  catches a forgotten run.
- Undo: delete `docs/codelab/`, `docs/index.html`, `codelab/site/` and the two scripts; the Markdown is unchanged.
