# ADR 0058: An aport for the OpenPLC Runtime itself

Status: accepted (12 Dec 2026).

## Context

The QNX apk repositories have no OpenPLC package. qnx-ports/build-files#357 (another entrant)
cross-compiles the runtime core from a Linux host; it does not package the REST server or the
scripts that compile a program uploaded from the OpenPLC Editor, which a PLC user needs on the
target. Our installer (`port/qnx/install-qnx.sh`) does all of it, but only from a clone of this
repository. The same patch series built and passed T3 on upstream v4.4.1 (L7c).

The REST server needs Flask, Flask-Login, Flask-JWT-Extended, Flask-SQLAlchemy, Flask-SocketIO,
PyJWT and their dependencies. None of them is in the QNX 8.0.5 `core`/`extra` repositories
(checked with `apk search` on the target, 12 Dec 2026).

## Decision

- `aports/extra/openplc-runtime`: upstream v4.4.1 tag archive plus our 10 patches as files in the
  recipe folder, identical to `patches/` (a unit test compares the bytes), built natively with
  upstream's CMake into `./build`, installed in `/usr/lib/openplc-runtime`.
- The runtime compiles uploads into its own tree (`build/`, `core/generated/`), as upstream
  designed it, so the tree is one directory the root-run server writes to. No `/opt` (no aport in
  the qnx-ports tree installs there).
- The Python requirements stay with pip, in the runtime's own venv, made by
  `openplc-runtime setup` (packaged launcher). Packaging the Flask chain as aports (about 15
  packages) is a separate piece of work; when they exist, `setup` can stop calling pip for them.
- QNX work-arounds that our installer has and the package needs to start at all are in the
  launcher: the HTTPS certificate from a config file (openssl `-addext` crash), `/run` linked to
  `/var/run`, poll as the default Python selector (ADR 0054). Lab-only parts of the installer stay
  out: slm supervision, the watchdog, the non-root service user, the `qnx_resmgr` plugin.
- psutil comes from `python3-psutil`. The bugs our installer patches in a venv copy (ADR 0052) are
  in qnx-ports/psutil#2; the fresh-image install shows whether the runtime reaches RUNNING with the
  package as it is.

## Consequences

- `scripts/qnx-aports.sh openplc-runtime` builds and checks it like the Python aports
  (`results/qnx/apk-openplc-runtime.log`, smoke check in `tests/apk/smoke.py`).
- The pull request to qnx-ports/aports waits for the install on a fresh image with a test program
  RUNNING, and for flag `QNX-PRPORT5`.
- Way back: drop the folder; the installer path is unchanged.
