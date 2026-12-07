# ADR 0026: Submission text follows the event rules

- Status: accepted
- Date: 2026-12-08
- Revises: ADR 0023 (end card label), ADR 0024 (section on tools)

## Context

The official rules of the QNX Global Hackathon ask for a working project, a public repository, a demo
video and English text. They have no clause on development tools. The criterion "Innovation & AI
Creativity" is scored on what the project does. An earlier version of the README, the form text and the
slides spent that space on how the code was written instead of on QNX.

## Decision

- The repository and the submission carry no section on development tools. The tools note, the
  README section "How this was built" and the form section on tools are removed.
- The Innovation paragraph in `docs/hantar/HANTAR.md` and slide 10 ("QNX-specific") name the four QNX
  mechanisms the port uses, each with its file: the `/dev/openplc` resource manager on a fixed-priority
  channel (`plugins/qnx_resmgr/qnx_resmgr_dev.c`), `slm` start at boot and restart
  (`port/qnx/install-qnx.sh`), the runtime without root under `on -u` with four abilities
  (`scripts/qnx-nonroot.sh`, ADR 0025), and `ThreadCtl` run masks (`patches/0008-*`).
  `tests/unit/test_hantar.py` checks both: no section on tools, and each mechanism named.
- The owner's Q&A in Malay is a private note, so it leaves the repository.
- The README header gets a demo link and the brand line used across my entries.
- Git history and the patch files are not rewritten; log lines quote commit hashes from them.

## Consequences

- Older records keep their meaning with a neutral wording and a "Revised by ADR 0026" line.
- The video end card is changed in the next video build (plan row P1b).
- Undo: revert the commit; the deck is rebuilt from `deck/kandungan.json`.
- Educational prototype, not for controlling real machinery.
