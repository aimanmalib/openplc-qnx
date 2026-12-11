# ADR 0034: The same patches on upstream v4.4.0, next to the v4.3.2 pin

- Status: accepted
- Date: 2026-12-11

## Context

The port is pinned at v4.3.2 (`UPSTREAM`), the last tag before v4.4.0 added a licensing module with a
hardware ID reader. Two other QNX ports in the same week used v4.4.0. A reader can fairly ask whether
the nine patches only work on the older tag.

On a scratch checkout of v4.4.0 all nine patches apply with plain `git am`. On the target the core
and the `qnx_resmgr` plugin build with clang (the plugin with `-Werror`). The first T3 on v4.4.0 then
failed at "compile on the runtime": v4.4.0's `scripts/compile-clean.sh` flushes the new library with
`sync -- FILE DIR`, and the QNX `sync` utility takes no operands. Given any, it prints its usage and
exits 1, and the script runs under `set -e`.

## Decision

- The pin stays v4.3.2. Moving it now would change every log, the video and the codelab in the
  last days before the deadline.
- `patches/v4.4.0.upstream` pins v4.4.0 (tag, commit, tag object). Its `extra_patches=v4.4.0` key
  names a folder next to it with patches only that tag needs. Today that is one patch:
  `0010-fix-compile-call-sync-without-operands-on-QNX.patch` (on QNX, plain `sync`, as upstream
  already does on Windows). It does not go into `patches/`, because v4.3.2 has no such line.
- `port/qnx/install-qnx.sh` reads another pin file from `OPENPLC_UPSTREAM_FILE`, and applies the
  pin's extra folder after `patches/*.patch`. `scripts/apply-patches.sh` does the same with
  `UPSTREAM_FILE`.
- `scripts/qnx-upstream-next.sh` installs v4.4.0 on the target into its own prefix, venv and data
  directory (`OPENPLC_PREFIX-v4.4.0`, `OPENPLC_PERSISTENT_DATA_DIR-v4.4.0`), with its own lab
  admin file, runs T3 (`T3_SUFFIX=-v4.4.0`), then re-copies the repository and runs the installer
  with the default pin, so the pinned install is the active one again.
- CI applies the series to both tags.

## Consequences

- `results/qnx/T3-v4.4.0.md`: 21 of 21 on v4.4.0, repository at the commit that added the patch.
  `results/qnx/build-v4.4.0.log` shows the ten patches going in, `build-v4.4.0-restore.log` the
  return to v4.3.2.
- Only T3 runs on v4.4.0. T1, T2, the resmgr logs and the video stay on v4.3.2.
- The extra patch is a candidate for the upstream changes prepared in `docs/upstream/`.
- Undo: delete `patches/v4.4.0*`, the CI step and the script; the v4.3.2 path does not use them.
