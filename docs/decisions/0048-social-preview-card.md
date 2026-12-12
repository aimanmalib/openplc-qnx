# ADR 0048: a social preview card at 1280 x 640

- Status: accepted
- Date: 2026-12-12

## Context

A link to the repository shows GitHub's default preview: the owner's avatar and the repository name.
GitHub takes a custom image at 1280 x 640 (Settings, General, Social preview). Chat apps and forums
use the same image when someone pastes the link. The image is a settings upload, not a file the
repository can point to.

## Decision

- `deck/gallery.json` gets a `social` block: size, output folder `docs/gallery/social/`, the name,
  one line, three facts, the logo and the tank page screenshot with a crop box. `scripts/gallery.py`
  renders it with the gallery's palette and display font (`--set social`, also part of `all`).
- Layout: name and logo top left, the line under it, the facts at the bottom left, the tank page
  (crop of `docs/codelab/en/img/tank-on-qnx.png`) framed on the right. Text stays more than 40 px
  inside the edge, the margin GitHub leaves on its own previews.
- A fact can name a log and a pattern. The build fails when the pattern is not in that committed
  log, so the counts on the card ("34 of 34 attacks refused") follow the logs. A test requires
  every fact with a digit (other than `/dev/openplc`) to name its log. No timing figures.
- The upload is a step for the owner or a delegate: the PNG is copied to the portal drop and
  listed as a settings item for the entry. After the repository is public, the GraphQL field
  `usesCustomOpenGraphImage` confirms it.

## Consequences

- Changing the facts or the screenshot means running `scripts/gallery.py --set social` and uploading
  the new PNG again; the repository does not update the setting.
- Back out: delete the `social` block, `docs/gallery/social/` and the social functions in
  `scripts/gallery.py`; the other two sets are unchanged.
