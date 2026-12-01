# ADR 0017: CPU affinity on QNX, the Modbus master test, and the skills draft (stretch R5, R3, R2)

- Status: accepted
- Date: 2026-12-01

## Context

PRD section 3 lists the stretch goals in this order: R5 (a lesson for `qnx/qnx-agent-skills`), R3 (CPU
affinity on QNX like upstream's Linux branch), R2 (the Python Modbus master plugin working). Nothing may be
opened in public by the build (K5).

At v4.3.2, `plc_task_body()` in `core/src/plc_app/plc_state_manager.cpp` pins a task thread when
`ctx->cpu_affinity_mask` is not zero: `pthread_setaffinity_np()` on Linux, a log line elsewhere. Upstream
always sets the mask to 0 (its comment says a later phase will read it from `CPU_AFFINITY`), so at the
pinned tag no thread is pinned on Linux either.

## Decision

- **R3, patch 0008.** The pinning moves into `plc_set_thread_affinity(uint64_t mask)` in a new header
  `core/src/plc_app/thread_affinity.h`, with a QNX branch: `ThreadCtl_r(_NTO_TCTL_RUNMASK, mask)` (the run
  mask goes by value; on 64-bit QNX it covers CPUs 0..63, the same range as the Linux loop). The function
  returns an error number and the caller logs it. That also corrects the Linux warning, which printed
  `errno` although `pthread_setaffinity_np()` returns its error. Nothing else changes on Linux. The mask is
  still 0 at the pinned tag; the patch does not invent a setting upstream does not have.
- **Test of the helper, not of a setting that does not exist.** `port/qnx/tests/affinity_test.c` includes
  the patched header and, in a fresh thread, pins to each online CPU and reads the mask back from the kernel
  (QNX: `_NTO_TCTL_RUNMASK_GET_AND_SET` with 0; Linux: `pthread_getaffinity_np()`), then all CPUs, a zero
  mask (no-op) and an absent CPU (refused). `scripts/qnx-affinity.sh` builds and runs it on the target as
  the login user, not root: `results/qnx/affinity.log` (4 CPUs, PASS). On the host it passes with gcc too.
  `results/qnx/build-affinity.log`: the installer with 8 patches rebuilds `plc_main` on the target.
- **Installer bug found on the way.** The target held a checkout with 7 patches; with 8 in the repository,
  `install-qnx.sh` ran `git am` for the whole series on top and failed on 0001. A failed run also left an
  `am` session that root could not abort (`git` has no identity for root on the QSTI). `step_patches` now
  aborts any session with an explicit identity and resets to the pinned tag when the applied count differs;
  `install-qnx.sh --patches` runs only this step. Regression test:
  `test_patches_follow_a_changed_series` (red on both old versions with the target's errors).
- **R2.** The tank program as the Editor built it enables `modbus_master` and leaves `qnx_resmgr` off, so
  Modbus is the PLC's only input path. `demo/tank/tests/modbus-scenarios.py` (stdlib, login user) runs
  `plant.py --io modbus` on the target and checks: the pump switches on and off and the level stays between
  the thresholds; a stop input written to the plant's server (seen by the PLC only through the master) holds
  the pump off; cleared, the pump runs again. `scripts/qnx-tank-modbus.sh` restarts the runtime first (the
  `plc_main` with patch 0008), uploads, and writes `results/qnx/tank-modbus.log` (PASS). Like the other
  logs, it reports levels and pass/fail only, no timings (M1).
- **R5.** `docs/upstream/qnx-agent-skills-lesson.md` drafts additions to `skills/qnx-platform-facts` with
  facts this port proved and the skill set lacks, each with its evidence file. Not opened (K5); the owner
  decides at the public step.

## Not done

- R4 (core without root, minimal `procmgr` abilities) is still open: done before the feature freeze, or cut.
- The Linux reference was not re-run with patch 0008: the host had under 20 GB free and the reference image
  had been pruned, so the build rule forbids rebuilding it now. Patch 0008 changes no Linux behaviour except
  the warning text, and `affinity_test.c` exercises the Linux branch on the host. A later
  `scripts/linux-reference.sh --patched` run, when disk allows, closes this.

## Way back

Delete `patches/0008-*`; `install-qnx.sh` then resets the target checkout to the tag and applies 7.
