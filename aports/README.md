# aports for QNX 8.0: openplc-runtime, python3-pyserial, python3-pymodbus

Three Python packages the OpenPLC runtime uses (`pyserial>=3.5`, `python-dotenv`, `pymodbus`)
were not in the QNX apk repositories when I checked (QNX 8.0.5 `core`/`extra` on the target, and
the `qnx-ports/aports` tree of 30 Nov 2026), and no open pull request added them. Since then
`python3-dotenv` was added upstream in qnx-ports/aports#947 (merged 7 Dec 2026), so I removed my
recipe for it. The two that remain are now open pull requests. These aports
build them natively on the QNX target with `abuild`, in the layout of `qnx-ports/aports`
(`extra/<pkgname>/APKBUILD`).

Pull requests (opened 12 Dec 2026, one package each, same files as this folder):
`python3-pyserial` = qnx-ports/aports#983, `python3-pymodbus` = qnx-ports/aports#984. The built
packages stay on my lab target. Educational prototype, not for controlling real machinery.

How to check them: `scripts/qnx-aports.sh` (one log per package, `results/qnx/apk-<pkgname>.log`)
and `scripts/qnx-pymodbus-suite.sh` (`results/qnx/apk-python3-pymodbus-suite.log`).

## openplc-runtime 4.4.1 (new aport, ADR 0058)

- The OpenPLC Runtime itself: upstream release v4.4.1 (GitHub tag archive) with this repository's
  11 patches, byte for byte the files in `patches/` and `patches/v4.4.0/` (`tests/unit/test_aports.py`
  checks it). Each patch names its upstream issue or pull request in an `Upstream:` line; 0011's
  issue is not opened yet, so its line points at the upstream code (ADR 0062). The same series built and
  passed T3 on v4.4.1 on the target (`results/qnx/T3-v4.4.1.md`).
- `build()` runs upstream's CMake build of `plc_main` in `./build`, where the REST server starts it
  and where `scripts/compile.sh` builds a program uploaded from the editor. `package()` installs
  the parts the runtime uses at run time in `/usr/lib/openplc-runtime` (core sources, scripts,
  REST server, `build/plc_main`), not the tests, docs, Docker and Windows files.
- Run-time dependencies: the compiler and `bash` (upload compile), `python3-pyserial` and
  `python3-pymodbus` (the two pull requests above), `openssl`, and `python3-psutil>=7.2.2_alpha3`. With
  the older `7.2.2_alpha-r0` the REST server stops at start-up (`AttributeError: 'Process' object has no
  attribute 'self'` in `create_time`); `7.2.2_alpha3` (qnx-ports/aports#951) has that fix, and the
  runtime runs with it as packaged.
- Flask and the other REST server requirements are not packaged for QNX. `openplc-runtime setup`
  (`openplc-runtime.sh`) installs the pinned `requirements.txt` with pip into the runtime's own
  venv, as upstream's `start_openplc.sh` does, makes the Modbus plugins' venvs and writes the HTTPS
  certificate from a config file (`openssl req -addext` crashes on QNX 8.0). `openplc-runtime run`
  starts the REST server with poll as Python's default selector (ADR 0054).
- `options="!check"`: upstream's tests need pytest and the Flask packages.
- Found with the smoke check: the QNX `install` command ignores `-m` when its source is a
  symlink, and abuild links local sources into `$srcdir`, so the launcher was packaged 0644. The
  recipe sets the mode with `chmod` after `install`.
- abuild warns `so dependency missing` for `libc++`, `qnx-gcc-libs`, `qnx-io-sock` and
  `qnx-microkernel`: `plc_main` links QNX system libraries that no package in the configured
  repositories provides. `ldd` resolves all of them on the target (smoke check).
- Results on the target: `results/qnx/apk-openplc-runtime.log` (fetch, checksums, the 11 patches
  apply, `abuild -r`, smoke check). `scripts/qnx-aport-run.sh` installs the built package on the lab
  image, runs `openplc-runtime setup` and `run` with an empty data directory, and puts T3 through it:
  upload of the tank program, compile on the target, the PLC running, Modbus, stop and start, 21 of 21
  (`results/qnx/T3-apk.md`, `results/qnx/aport-run.log`). Then it removes the package and what it
  made, puts back the lab's psutil version and starts the lab install again.
- Not opened as a pull request yet: it goes to qnx-ports/aports after an install on a fresh image.

## What the gate does on the target

For each package, following the validation gate of the `qnx-apk-packaging` skill:
name not in the configured repositories → `abuild fetch` + `verify` (sha512sums) → clean
`unpack prepare` (patches apply, no `.rej`) → clean `abuild -r -c -K` (build, upstream tests,
package, signed local index) → shared objects (none: both are `noarch`) and the `depend`
lines read from each built `.apk` → install from the local repository, run
`tests/apk/smoke.py <pkgname>`, remove again.

## python3-pyserial 3.5 (from Alpine `community/py3-pyserial`)

- Latest upstream release. Alpine logic kept: the `unittest.findTestCases` test patch and the
  `miniterm.py` / `list_ports.py` links in `/usr/bin`.
- Changed from Alpine: `py3-*` dependency names → `python3-*` (QNX naming); no `-pyc`
  subpackage (no aport in the QNX tree splits one); `pkgrel=0` (new in this tree).
- QNX patch `0002-list_ports_posix-add-QNX.patch`: on QNX (`sys.platform` is `qnx8`)
  `serial.tools.list_ports` raised `ImportError: Sorry: no implementation for your platform
  ('posix') available`. I found it with the smoke test. The patch adds a `qnx` branch next to
  the other Unix branches that lists `/dev/ser[0-9]*` (the names the QNX serial drivers
  create). On the target it now lists `/dev/ser1` and `/dev/ser2`. The upstream test suite runs
  in `check()`.

## python3-dotenv: available upstream

`python3-dotenv` 1.2.4 is in `qnx-ports/aports` (`extra/python3-dotenv`, #947). My recipe for the
same version was removed (ADR 0029); its 1 Dec build log stays in `results/qnx/apk-python3-dotenv.log`,
and `tests/apk/smoke.py python3-dotenv` still checks the upstream package.

## python3-pymodbus 3.16.3 (new aport, no Alpine aport exists)

- Latest upstream release. The OpenPLC runtime v4.3.2 pins `pymodbus==3.11.2` and installs it
  into its own venv with pip, so this package does not replace that pin; it makes pymodbus
  available to other QNX users.
- Source is the GitHub release archive (it has `test/` and `examples/`; the PyPI sdist does not).
- `options="!check"`: the suite needs `pytest-asyncio` and `pytest-timeout`. `pytest-timeout` is
  in `extra` now; `pytest-asyncio` is still an open pull request (qnx-ports/aports#819, 10 Dec 2026). Instead, `scripts/qnx-pymodbus-suite.sh` runs the release's `test/`
  directory against the installed package in a throwaway venv where pip adds only those two
  tools (versions from the release's `pyproject.toml`). The simulator tests are left out
  because they need `aiohttp`, which is not packaged for QNX either; the package still installs
  the `pymodbus.simulator` entry point, which needs `aiohttp` at run time.
- Result and the cause of every failure: see "pymodbus upstream suite" below.

## Notes for the pull requests

- `# Maintainer:` is empty on purpose: no packager identity is configured on the target, and the
  name on a contribution is the owner's decision.
- One package per review, dependency first (`python3-pyserial` #983 before `python3-pymodbus` #984).
- Commit subjects in the house form: `extra/python3-pyserial: new aport`.

## pymodbus upstream suite

From `results/qnx/apk-python3-pymodbus-suite.log` (pymodbus imported from
`/usr/lib/python3.14/site-packages`, the installed package): 1710 passed, 5 skipped, 3 failed.
Each failure, with what I found:

| Test | Cause |
|---|---|
| `test/client/test_client.py::TestClientBase::test_sync_block` | Lab environment. The test expects nothing to listen on 127.0.0.1:502; on my target the OpenPLC runtime's own Modbus TCP server listens there (checked with `netstat -an`). Not a package defect. |
| `test/examples/test_examples.py::TestExamples::test_simulator3` | Starts the simulator, which needs `aiohttp` (`NameError: name 'web' is not defined`). Same reason the simulator test files are left out. |
| `test/server/test_server_asyncio.py::TestAsyncioServer::test_async_udp_server_roundtrip` | Open. The test waits for a UDP reply with a short fixed timeout and got `TimeoutError` in the QEMU lab VM. The matching UDP exception test passes. Cause not established (QEMU scheduling or QNX behaviour); I did not skip or patch it. Next step: run it alone, repeated, and on hardware. |

The pyserial suite runs inside `check()`; its counts are in its log.
