# SPDX-License-Identifier: GPL-3.0-only
"""Patch 0011 on the QNX target: the EtherDOG leftover search finds a running copy of a binary.

Run on the target by scripts/qnx-exefile-check.sh, with the runtime venv's python3, from the
installed runtime (so `webserver.etherdog_manager` is the patched file), as:

    python3 - <scratch dir>

Prints one PASS or FAIL line per check and a count. Exit 0 only when every check passes.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from webserver import etherdog_manager
from webserver.etherdog_manager import EtherDogManager

results: list[tuple[bool, str]] = []


def check(ok: bool, text: str) -> None:
    results.append((ok, text))
    print(f"{'PASS' if ok else 'FAIL'} {text}")


def readlink_search(binary: str) -> list[int]:
    """The search as upstream wrote it: readlink /proc/<pid>/exe (what 0011 replaces on QNX)."""
    target = os.path.realpath(binary)
    pids = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            exe = os.readlink(entry / "exe")
        except OSError:
            continue
        if os.path.realpath(exe) == target:
            pids.append(int(entry.name))
    return pids


def main(scratch: Path) -> int:
    run_dir = scratch / "run"
    run_dir.mkdir()
    # A single-purpose ELF. /usr/bin/python3.14 is a small launcher for libpython, so a copy of it
    # under another name still runs; a copy of a toybox command does not (see the last check).
    binary = scratch / "etherdog-bin"
    shutil.copy(os.path.realpath(sys.executable), binary)
    leftover = subprocess.Popen([str(binary), "-c", "import time; time.sleep(30)"])
    try:
        time.sleep(1)
        check(leftover.poll() is None, "the copy named etherdog-bin is running")
        proc = Path(f"/proc/{leftover.pid}")
        check(not os.path.lexists(proc / "exe"), "QNX procfs has no /proc/<pid>/exe")
        data = (proc / "exefile").read_bytes()
        named = os.fsdecode(data.split(b"\0", 1)[0])
        check(data.endswith(b"\0") and os.path.realpath(named) == os.path.realpath(binary),
              "/proc/<pid>/exefile holds the copy's path with a trailing NUL")
        check(readlink_search(str(binary)) == [], "the readlink search (upstream, before 0011) finds nothing")
        found = etherdog_manager._processes_running(str(binary))
        check(found == [leftover.pid], "the patched search finds exactly the running copy")
        # The copy is this check's own child: after SIGKILL it stays a zombie until wait() below
        # reaps it, so the manager may log that it "did not exit". wait() gives the real outcome.
        EtherDogManager(binary=str(binary), run_dir=run_dir)._kill_leftovers()
        try:
            code = leftover.wait(timeout=5)
        except subprocess.TimeoutExpired:
            code = None
        check(code is not None and code != 0, "_kill_leftovers() stops the copy")
    finally:
        if leftover.poll() is None:
            leftover.kill()
            leftover.wait()

    # Why the upstream test still fails on the QSTI: it copies `sleep`, and on this image every
    # coreutils command is one toybox binary that picks the command from its own name.
    sleep_copy = scratch / "sleep-copy"
    shutil.copy(shutil.which("sleep"), sleep_copy)
    run = subprocess.run([str(sleep_copy), "1"], capture_output=True, text=True, timeout=10)
    check(run.returncode != 0 and "toybox" in run.stderr,
          "a copy of `sleep` under another name exits at once (toybox: unknown command)")

    passed = sum(ok for ok, _ in results)
    print(f"{passed} of {len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
