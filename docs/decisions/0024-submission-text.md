# ADR 0024: Submission text in one Markdown file, a generated copy sheet, and only live links in the deck

- Status: accepted
- Date: 2026-12-01
- Revised by ADR 0026 (the section on tools is gone).

## Context

PRD 8 and plan row P24 ask for the form text (`docs/hantar/HANTAR.md`, English, 500 to 900 words, the Devpost
headings plus "Evidence of QNX use", "Limitations", a section on tools and one labelled paragraph per judging
criterion), an owner Q&A in Malay, a complete `hantar.json`, and an HTML copy of the form text for the owner.
The repository is private until the owner opens it on submission day (PRD K5), so its URL and the GitHub Pages
codelab URL answer 404 today. The hackathon check `semak_hantar` failed D4 because the deck PDF had no link.

## Decision

- `docs/hantar/HANTAR.md` holds every form field as a `## Field` section; the description is the text between
  `<!-- huraian mula -->` and `<!-- huraian akhir -->`. `hantar.json` checks the tagline (140 characters) and the
  description (500 to 900 words) from these markers.
- `scripts/hantar-html.py OUT` turns it into one HTML sheet with a Copy button per field (`--check` = stale
  test). The owner copy lives in the FILE DROP, not in git.
- `hantar.json` `url[]` and `repo_awam_perlu` stay empty and false until the repository is public: PRD 8 says
  not to fill fields for links that do not exist yet. `youtube[]` is the owner's step (O6).
- The deck cover links the upstream project only. A link to this repository would fail the deck link check
  while the repository is private.

## Consequences

- Editing the form text = edit `HANTAR.md`, run `tests/unit/test_hantar.py`, then `scripts/hantar-html.py` to the
  FILE DROP copy.
- After the owner opens the repository: add the codelab URL to `url[]` and set `repo_awam_perlu` to true.

## Undo

Delete `scripts/hantar-html.py` and its test; the Markdown stays usable on its own.
