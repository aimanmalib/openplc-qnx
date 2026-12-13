# ADR 0060: Pages is deployed by a workflow that waits for the repository to be public

Status: accepted (13 Dec 2026).

## Context

ADR 0059 built the site in `docs/`, but nothing published it. The repository stays private until the
reveal shortly before the deadline, and GitHub Pages on a private repository is not served on this plan
(`GET /repos/aimanmalib/openplc-qnx/pages` answers 404). Judges open the site after the reveal, so it has
to go live without a manual step and without turning CI red while the repository is private.

## Decision

- `.github/workflows/pages.yml` runs on every push to `main` and on manual dispatch. Its one job has
  `if: ${{ !github.event.repository.private }}`: while the repository is private the job is skipped
  (grey, not red).
- The job checks out, uploads `docs/` with `actions/upload-pages-artifact` and deploys with
  `actions/deploy-pages`. All three actions are pinned by full commit SHA, as in `ci.yml`. Permissions
  are `contents: read`, `pages: write`, `id-token: write`; `concurrency: pages` keeps deploys in order.
  No secrets are used.
- The site is static files only: no target software, images, SDK or binaries (QDL 4.2.6).
  `tests/unit/test_pages_workflow.py` checks the workflow shape, that the five pages exist, that every
  local `href`/`src` on them resolves to a file inside `docs/`, and that no ELF or disk image is under
  `docs/`.

## Consequences

- After the repository is public, Pages must be enabled with source "GitHub Actions" once
  (`POST /repos/aimanmalib/openplc-qnx/pages` with `build_type=workflow`) and the workflow run once
  (`gh workflow run pages.yml`). The submission tooling does this when `demo.url` is the github.io URL;
  otherwise the reveal-night slice does it by hand.
- A broken relative link in a published page fails the unit tests before it reaches Pages.

Revert: `git revert` this commit, then `gh api -X DELETE repos/aimanmalib/openplc-qnx/pages` if Pages was
enabled.
