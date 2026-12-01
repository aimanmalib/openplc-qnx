# Draft: platform facts for `qnx/qnx-agent-skills`

Status: **draft, not submitted.** Nothing here has been opened as an issue or a pull request. Opening one is
the repository owner's decision (see the project's public-step rules); until then this file only records
what the port proved, in the form a skill takes.

Target of the draft: `skills/qnx-platform-facts/SKILL.md` in `qnx/qnx-agent-skills` (read at commit
`52b43f8`). The skill says its "Confirmed self-hosted toolchain quirks" come from native work on QNX 8.0.
The facts below are of the same kind and are not in the skill at that commit (checked by searching the
skill set for each term). Every fact comes from a native build or run on QNX 8.0.0 x86_64 (the QNX
Software Development Platform quick-start target image, QSTI, in QEMU), and each one names the evidence
in this repository. The wording is mine; no text is copied from QNX documentation.

Educational prototype, not for controlling real machinery.

## Proposed text

### Threads and scheduling

- **Priority 0 belongs to the idle thread.** `pthread_create()` with `SCHED_OTHER` and an explicit priority
  of 0 fails with `EINVAL` on QNX (Linux accepts 0 for `SCHED_OTHER`). Code that asks for "priority 0,
  normal policy" needs a QNX value; 10 is the priority QNX gives ordinary threads.
  Evidence: `patches/0007-fix-socket-give-the-transition-worker-a-valid-priori.patch`, ADR 0010.
- **CPU affinity is `ThreadCtl(_NTO_TCTL_RUNMASK, mask)`, with the mask passed by value**, not
  `pthread_setaffinity_np()` / `cpu_set_t`. `ThreadCtl_r()` returns the error number instead of setting
  `errno`. A mask naming only CPUs that do not exist is refused with `EINVAL`. To read the current mask
  without changing it, call `ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, &m)` with `m = 0`.
  Evidence: `patches/0008-feat-core-pin-PLC-task-threads-with-ThreadCtl-on-QNX.patch`,
  `port/qnx/tests/affinity_test.c`, `results/qnx/affinity.log`, ADR 0017.

### Build

- **QNX's fortified headers break clang builds that include `Python.h`.** With `_FORTIFY_SOURCE` on, the
  `<wchar.h>` wrappers use `__builtin_va_arg_pack`, which clang lacks. Leave `_FORTIFY_SOURCE` off on QNX.
  Evidence: `patches/0001-build-skip-_FORTIFY_SOURCE-on-QNX.patch`, ADR 0010.
- **The clang QNX driver ignores `-rdynamic`.** A program whose `dlopen()`ed plugins call back into it
  needs `-Wl,--export-dynamic` (the plugin otherwise fails with "Unresolved symbols"). Sockets need
  `-lsocket`. Evidence: `patches/0004-build-link-libsocket-and-export-runtime-symbols-on-Q.patch`.
- **`-fno-gnu-unique` is a GCC flag**; clang rejects it. Evidence: `patches/0006-…`.
- **There is no `/proc/meminfo`.** Total memory is in the `pidin info` header (this complements the
  skill's `sysconf(_SC_PHYS_PAGES)` note). Evidence: `patches/0005-fix-compile-read-total-memory-with-pidin-on-QNX.patch`.

### Files and processes

- **`/tmp` on the QSTI is a link to `/data/var/tmp`, and `symlink()` through that link fails with
  `ENOSYS`.** The same call on the physical path works. Tests that create symlinks under `/tmp` fail for
  this reason only. Evidence: ADR 0012, `results/qnx/T2.md`.
- **procfs has no `/proc/<pid>/exe`**; QNX has `/proc/<pid>/exefile` (a file holding the path).
  Evidence: ADR 0012.
- **A resource manager does not receive opens of its own paths from its own process** unless it attaches
  with `_RESMGR_FLAG_SELF`. A self-test must open the device from a child process. Evidence: ADR 0014.
- **`dlclose()` unloads the shared object**, so a plugin's threads must be joined before it is closed.
  Evidence: `results/qnx/T3.md` (stop then start from a fresh state), ADR 0010.

### The QSTI image (as shipped in QNX SDP 8.0)

- **`/bin/sh` is the QNX `ksh`**, where `stop` is a built-in alias: a shell function named `stop` is a syntax
  error. `/usr/bin/sh` is bash once installed from apk. Check scripts with `ksh -n`. Evidence:
  `port/qnx/openplc-ctl.sh` (comment at the function names).
- **Non-interactive SSH sessions get `PATH=/proc/boot:/system/bin`**, so apk-installed tools in `/usr/bin`
  are not found. Set `PATH` at the start of every remote command. Evidence: ADR 0009.
- **SSH logins as root are refused**; root work goes through `sudo`. Evidence: ADR 0009.
- **The init system is `slm`, not OpenRC** (the `openrc` package installs but is not init, and the boot
  `slm` configuration is read-only). A service that should start at boot and be restarted on exit can run
  under a second `slm` instance with its own configuration, started from `/usr/etc/startup/post_startup.sh`.
  Evidence: ADR 0013, `results/qnx/install-bersih.log`.
- **The `openssl` command line program crashes (`SIGSEGV`) on `req -addext`**; the same extension given
  through `-config` works. Evidence: ADR 0011.
- **As root, `git` has no identity**, so `git am` and even `git am --abort` stop with "unable to auto-detect
  email address". Pass `-c user.name=… -c user.email=…`. Evidence: `port/qnx/install-qnx.sh`
  (`step_patches`), `tests/unit/test_port_skeleton.py`.

### Python packages from the QNX apk repository

- **`python3-psutil` 7.2.2 cannot create a `Process` on QNX 8.0** (`proc_is_zombie` is missing, so
  `process_iter()` raises `AttributeError` on `ESRCH`; also `self.self`, ppid and cpu_times errors).
  Evidence: `port/qnx/psutil-qnx.patch`, ADR 0012, `results/qnx/install-psutil-fix.log`.
- **pyserial's `list_ports` has no branch for `sys.platform == "qnx8"`** and raises `ImportError`.
  Evidence: `aports/extra/python3-pyserial/0002-list_ports_posix-add-QNX.patch`, ADR 0016,
  `results/qnx/apk-*.log`.

## How the facts were checked

An AI coding agent (Claude Code, with the `qnx-agent-skills` skills loaded) ran each step on the target
over SSH and wrote the scripts that produced the logs; a separate reviewer checked each slice of work; the
repository owner decides what becomes public.
