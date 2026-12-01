# ADR 0008: Codelab command blocks carry T5 markers

- Status: accepted
- Date: 2026-11-29

## Context

PRD 4.10 says the T5 clean-image test runs the command blocks of the English codelab, so the page a reader
copies from is the page that is tested. Some blocks cannot run in a script: opening a browser, using OpenPLC
Editor, or rebuilding after the reader edits C code. One block cannot run as written before the repository is
public: `git clone` of a private repository. A silent rule such as "run every `sh` block" would either break
on those blocks or skip them without anyone noticing.

## Decision

- Every ```` ```sh ```` (or `bash`) block in a codelab page has a marker on the line directly above it:
  `<!-- t5: target -->` (run as root on the target, through sudo as `qnxuser`, in page order; ADR 0009), `<!-- t5: replace <key> -->` (the T5
  runner defines `t5_replace_<key>` and does that step its own way) or `<!-- t5: skip <reason> -->`.
- `scripts/codelab-arahan.py <page> --check` fails on a block without a marker, a marker that is not directly
  above a shell block, a skip without a reason, a `$ ` prompt (lines must be copyable), an unclosed fence, or
  a step count or total `Duration:` outside PRD 4.10 (10 to 12 steps, 45 to 60 minutes; `--steps`/`--minutes`).
- `--emit` prints one portable `sh` script with `set -eu`: the target blocks in page order and a call for each
  replace block. T5 (slice P18) defines `t5_replace_get_repo` (copy of `git archive HEAD`) and sources it.
- HTML comments are already used in `qnx/codelabs` pages, so the markers do not change the page format.
- The emitted script of the real page is checked with `sh -n` in the unit tests and with shellcheck by hand.

## Consequences

- The codelab text is written before the target is online; every command in it is a claim that T5 checks.
  Until T5 passes, the page keeps `status: draft` and has no screenshots.
- Undo: delete the markers and the script; the page renders the same.
