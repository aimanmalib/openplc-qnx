# ADR 0010: Seven upstream patches, each from an error on the target

- Status: accepted
- Date: 2026-12-01

## Context

PRD 4.4 asks for one-purpose patches on the pinned tag v4.3.2, written only after an error on the QNX
target (qnx-agent-skills: no patch from an untested change). The P5 drafts listed twelve candidates from
reading the code. The first native build on the QSTI (QNX clang 22.1.8) and the first program upload
showed which of them are real.

## Decision

`patches/` holds seven `git format-patch` files, applied by `scripts/apply-patches.sh` and by
`port/qnx/install-qnx.sh`. Linux builds compile the same code as before each patch.

| Patch | Error on the target | Change |
|---|---|---|
| 0001 build: skip _FORTIFY_SOURCE on QNX | every file that includes `Python.h` failed: QNX's fortified `<wchar.h>` wrappers expand `__builtin_va_arg_pack`, which clang does not provide | no `_FORTIFY_SOURCE` when `CMAKE_SYSTEM_NAME` is QNX |
| 0002 fix(utils): skip prctl timer slack on QNX | `sys/prctl.h` not found | timer slack block only off QNX |
| 0003 fix(retain): compare the blob length as size_t | clang `-Wtautological-constant-out-of-range-compare` with `-Werror` | compare in `size_t` |
| 0004 build: link libsocket and export runtime symbols on QNX | link error: socket API is in `libsocket`; clang's QNX driver ignores `-rdynamic`, and a small dlopen test failed with "Unresolved symbols" without `--export-dynamic` | `socket` library and `-Wl,--export-dynamic` on QNX |
| 0005 fix(compile): read total memory with pidin on QNX | upload failed: no `/proc/meminfo` | `pidin info` total on QNX |
| 0006 fix(compile): pass -fno-gnu-unique to GCC only | clang: unknown argument | flag only when the compiler is not clang |
| 0007 fix(socket): give the transition worker a valid priority on QNX | runtime log: "Failed to create transition thread (Invalid argument)"; QNX refuses SCHED_OTHER priority 0 | priority 10 on QNX |

Drafts that turned out not to be needed, with the line in `results/qnx/g0-inventori.log` that shows it:
`python3-embed.pc` comes with the `python3-dev` package (no CMake fallback); `MSG_NOSIGNAL` is defined;
`-ldl`, `-lrt` and `-lpthread` link; `g++` on the image is a wrapper around `clang++`, so the program
Makefile keeps calling it.

## Consequences

- The patch series is the port's contribution to upstream and the base of any pull request (opening one
  is the owner's decision, PRD K5). Each commit message names the error it fixes.
- Stop then start of a program depends on `dlclose()` unloading the library. With clang no
  `STB_GNU_UNIQUE` symbols are emitted, and T3 on the target checks the behaviour itself (counter back to 0).
- Undo: delete a file from `patches/`; the installer applies what is left.
