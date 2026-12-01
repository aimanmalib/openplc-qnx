# Use of AI tools

I built this project with AI coding agents. This file says who did what, and how the work was checked.

## Roles

- **Me (owner):** I chose the project and its scope, set the rules the agents follow, and approve every
  public action: opening the repository, pull requests, issues, the video and the submission.
- **Claude Code (Anthropic), builder agent:** wrote the patches, scripts, plugin, demo, tests, codelab
  and documentation. It reached the QNX target over SSH and built on the target with the clang that
  the QNX image ships. It followed the porting rules of
  [qnx/qnx-agent-skills](https://github.com/qnx/qnx-agent-skills): prove claims with command output,
  and never turn an untested change into a patch.
- **Separate reviewer agent:** read the diff and the live state of every work slice before it
  counted as done.

## How the target was reached

The QNX target is the QSTI image in QEMU on my laptop. The agent had one restricted SSH key: it can
start, stop and reset the virtual machine and reach four forwarded ports, and nothing else on the
laptop. It never held my myQNX login. No QNX software runs on a server or in public CI.

## What is checked by machine on every slice

- Shell lint and Python unit tests on a clean `git archive` of the commit.
- `scripts/apply-patches.sh` applies the patch series cleanly to the pinned upstream tag.
- Secret scan, file size limits, and a check that no QNX files enter the repository.
- Public text rules: no timing figures about QNX, and every public page says it is an educational
  prototype.

## What I did by hand

- Installed the QNX Software Center, logged in to myQNX and installed the QSTI package.
- Approved the plan the agents work from, and answered their questions.

## Limits

AI agents make mistakes. Results in `results/` are produced by scripts, not written by hand, so a
claim can be traced to the output it came from. [`EVIDENCE.md`](EVIDENCE.md) lists each claim and
its log line.
