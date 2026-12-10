# ADR 0033: Compatibility matrix with third-party OpenPLC programs

- Status: accepted
- Date: 2026-12-11

## Context

Every program run on the target so far was my own: the tank demo, and upstream's test programs in
T1 and T2. A reader cannot tell from those whether programs that other people wrote for OpenPLC
also build and run on the QNX port. Programs in public repositories are mostly OpenPLC v3 `.st`
files: every POU in one file, a `CONFIGURATION` block at the end, and located variables that the
v3 runtime always backed with its Modbus slave. Editor v4, which builds what runtime v4 uploads,
keeps one POU per file, the task and instances in `project.json`, and refuses to build a located
variable that nothing produces ("Compilation aborted: N located variables have no producer").

## Decision

- The list is `tests/compat/programs.json`: repository, pinned commit, path, the licence the
  GitHub API reports, and the file's sha256. Only repositories with a licence are listed. The files
  are not copied into this repository; `scripts/compat.py build` fetches each one at its commit into
  the state folder and stops on a sha256 mismatch.
- `scripts/compat-project.py` moves the text into the Editor v4 layout and edits no POU body. The
  `CONFIGURATION` block becomes the task, instances and resource globals in `project.json`. Outputs
  and memory (`%QX`, `%QW`, `%MW`, `%MD`, `%ML`) get one Modbus TCP server sized to the highest
  address used, the same block as the tank demo. Inputs (`%IX`, `%IW`) get one Modbus TCP remote
  device, as the tank's `%IW0` has. Nothing needs to answer there for a program to build and run.
  A file with `TYPE` blocks is reported as a wrapper failure, not guessed.
- The build uses the real Editor (`scripts/editor-build.sh`, the same AppImage as the tank payload).
  The driver now also stops when the Editor stops a build, so a compile error is a result in
  seconds instead of a time-out.
- `scripts/qnx-compat.sh` uploads each `program.zip` through the REST API, waits for the compile on
  the target, starts the program, checks it is still `RUNNING` after a hold, checks the debug
  WebSocket MD5 against the payload, and stops it. It then uploads the tank program again so the
  lab is left as found. It writes `results/qnx/compat.log` (target header) and `compat.md`.
- A failure is a row with the step and the reason, never a removed program.

## Consequences

- "Pass" means the program builds and runs on the port. It does not mean its plant logic was
  exercised: nothing drives its inputs.
- The results name the Editor or the wrapper when they are the cause, so a failure is not read as
  a QNX port failure when it is not one.
- No timing or performance figure is recorded.
