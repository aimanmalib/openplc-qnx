# Use of AI tools

I built this project with AI coding agents. This file says who did what. It grows as the work lands.

## Roles

- **Me (owner):** I chose the project and its scope, set the rules the agents follow, and approve every
  public action (opening the repository, pull requests, issues, the video and the submission).
- **Claude Code (Anthropic), builder agent:** writes the patches, scripts, plugin, demo, tests and
  documentation. It reaches the QNX target over SSH and builds on the target with the QNX toolchain
  installed there. It follows the porting rules of
  [qnx/qnx-agent-skills](https://github.com/qnx/qnx-agent-skills): prove claims with command output, and
  never turn an untested change into a patch.
- **Separate reviewer agent:** reads the diff and the live state of every work slice before it counts
  as done.

## What is checked by machine on every slice

- Shell lint and Python unit tests on a clean `git archive` of the commit.
- `scripts/apply-patches.sh` applies the patch series cleanly to the pinned upstream tag.
- Secret scan, file size limits, and a check that no QNX files enter the repository.

## Limits

AI agents make mistakes. Results in `results/` are produced by scripts, not written by hand, so a claim
can be traced to the output it came from.
