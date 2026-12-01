# ADR 0020: T5 runs the codelab on a fresh image with the image's own sudo rules

- Status: accepted
- Date: 2026-12-01
- Amends: ADR 0009 (how T5 gets root)

## Context

ADR 0009 planned T5 like this: delete the lab's passwordless sudo rule, so that sudo asks for the
user's password as on a stock image, and answer it through `SUDO_ASKPASS`.

The first T5 attempt on a freshly reset QSTI layer stopped at that check: with the lab rule moved
aside, `sudo -n true` still worked. The stock image puts `qnxuser` in the `abuild` group, and its
`/etc/sudoers.d/01-abuild` (shipped with the image, same date as `/etc/group`) gives that group
`NOPASSWD: ALL`. So on the QSTI image, `qnxuser` already uses sudo without a password. The lab rule
adds nothing.

The first attempt also showed a gap in the codelab itself: the runtime enables only the plugins
whose `conf/<plugin>.json` is inside the uploaded bundle (ADR 0014). The Editor payload in
`demo/tank/payload/` has no `conf/qnx_resmgr.json`, so after step 4 as written, `/dev/openplc`
would not exist and step 5 could not work.

The second attempt found a bug in the installer. Our scripts always copied the repository to
`OPENPLC_PORT_DIR` (`/opt/openplc-qnx`) before running it, and the installer took the patches, the
`qnx_resmgr` plugin source and its settings from there. A reader runs the installer from a clone in
the home directory, so the installer printed `patches: none` and the core build failed on
`sys/prctl.h` (one of the things patch 0001 handles). No earlier test could see this.

## Decision

- `install-qnx.sh` has a new step after the packages: copy the repository it runs from into
  `OPENPLC_PORT_DIR` (skipped when it already runs from there). The copy is refreshed on every run,
  so a `git pull` followed by the installer brings in new patches. Two unit tests cover it; they fail
  on the old script.

- `scripts/qnx-t5.sh` checks that the image is fresh (no `/opt/openplc-runtime`), moves the lab rule
  aside (to a name with a dot, which sudo skips), logs the sudo rules left for `qnxuser`, and runs
  the codelab as root with `sudo -i`, like a reader. No password and no askpass helper are used. The
  lab rule is put back when the script ends.
- The commands come from `scripts/codelab-arahan.py --emit` (ADR 0008). The `git clone` block is
  replaced by a copy of `git archive HEAD` while the repository is private; `apk add git` from the
  same block still runs.
- The codelab's curl path builds the upload bundle with `scripts/payload.py variant`: the
  `/dev/openplc` settings added, the Modbus master settings dropped (the simulated tank uses
  `/dev/openplc`). The Editor path says that an Editor upload keeps `/dev/openplc` off.
- The page's commands do not stop on a wrong answer, so the script also checks the output for the
  answers the page promises: compile `SUCCESS`, `RUNNING`, the refused output write, and the pump
  on at level 100 and off at level 900.
- `sudo -i` starts a login shell that prints the image's welcome text, which quotes the image's
  default passwords. The log leaves out everything before the first codelab block, and names the
  codelab page by its path in the repository.
- U5 is written in the log in whole minutes, from the fresh-image check to the end of the codelab
  commands. It is a usability figure for readers (PRD 2.2), not a performance figure.

## Consequences

- T5 shows that the codelab works on the image as it ships, with no lab-only rule.
- Undo: delete `scripts/qnx-t5.sh` and this ADR; the codelab change stands on its own.
