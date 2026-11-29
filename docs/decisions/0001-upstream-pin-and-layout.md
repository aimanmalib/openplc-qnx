# ADR 0001: Pin OpenPLC Runtime v4.3.2 and keep upstream out of the repository

- Status: accepted
- Date: 2026-11-29

## Context

The hackathon category asks for a new repository with the porting work, which references the upstream
project by URL instead of carrying its history. It must not be a fork. OpenPLC Runtime v4.4.0 was released
on 2026-11-25 and adds licence validation and a hardware ID that needs root.

## Decision

- Pin tag `v4.3.2` (commit `9fb5e1a29b574806f5aea3a4e78202c7a5d658ee`). The pin lives in `UPSTREAM`.
  `scripts/fetch-upstream.sh` refuses to continue if the tag no longer points at that commit.
- Upstream is cloned into `upstream/`, which git ignores. Changes are a `git format-patch` series in
  `patches/`, one purpose per patch, applied by `scripts/apply-patches.sh` with `git am` on a clean
  checkout of the pinned commit.
- New QNX files live in `port/qnx/` and `plugins/qnx_resmgr/`. Results from the target go to `results/`
  with a header (`uname -a`, upstream sha, repository sha, UTC time) written by scripts.
- `scripts/sasaran.sh hidup` is the single check for whether the QNX target is reachable. The ssh
  config path comes from `OPENPLC_QNX_SSH_CONFIG`; no host names, addresses or keys are stored here.

## Consequences

- Moving to v4.4.0 later means rebasing the patch series and a new ADR.
- Anyone can rebuild the exact tree: fetch, apply patches, build on the target.
