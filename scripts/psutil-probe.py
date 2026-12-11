# SPDX-License-Identifier: GPL-3.0-only
"""Check the psutil Process calls OpenPLC needs on QNX, one PASS/FAIL line each.

Runs on the QNX target with the target's python3: python3 -s psutil-probe.py <psutil-tree>.
The tree is a psutil source checkout built in place (setup.py build_ext --inplace), so the
copy under test is the one in the tree, not the system package. The lines name the error
class only; no timing value is printed (the checks compare values, they do not report them).
Exit status: 0 when every check passed, 1 otherwise.
"""

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.abspath(sys.argv[1]))
import psutil  # noqa: E402  (the tree above must win over site-packages)

DAY = 86400
results = []


def check(name, fn):
    try:
        ok, why = fn()
    except Exception as err:  # the class of the error is the result
        ok, why = False, f"{type(err).__name__}: {err}"
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok else ' -- ' + why}")


def gone_child():
    """A Process for a child that has exited and been reaped."""
    child = subprocess.Popen(["/bin/sh", "-c", "read x"], stdin=subprocess.PIPE)
    proc = psutil.Process(child.pid)
    child.communicate(b"\n")
    return proc


def expect_no_such_process(method):
    proc = gone_child()
    try:
        getattr(proc, method)()
    except psutil.NoSuchProcess:
        return True, ""
    return False, f"{method}() on a process that has exited returned instead of NoSuchProcess"


def process_iter_churn(rounds=20, children=8):
    """process_iter() while short-lived children come and go must not raise."""
    for _ in range(rounds):
        kids = [subprocess.Popen(["/bin/sh", "-c", ":"]) for _ in range(children)]
        for p in psutil.process_iter(["ppid", "num_threads", "create_time"]):
            p.info  # noqa: B018  (the attrs were read by process_iter)
        for k in kids:
            k.wait()
    return True, ""


me = os.getpid()
print(f"# psutil {psutil.__version__} from {os.path.relpath(psutil.__file__, sys.argv[1])} in the tree")
check("Process(os.getpid())", lambda: (psutil.Process(me).pid == me, "wrong pid"))
check("create_time() is seconds since the epoch, not later than now",
      lambda: (lambda t: (time.time() - DAY < t <= time.time() + 1, "value not in seconds since the epoch"))(
          psutil.Process(me).create_time()))
check("num_threads() >= 1", lambda: (psutil.Process(me).num_threads() >= 1, "less than one thread"))
check("ppid() == os.getppid()", lambda: (psutil.Process(me).ppid() == os.getppid(), "different parent"))
check("cpu_times() user/system in seconds",
      lambda: (lambda c: (0 <= c.user < DAY and 0 <= c.system < DAY, "value not in seconds"))(
          psutil.Process(me).cpu_times()))
check("is_running()", lambda: (psutil.Process(me).is_running(), "own process not running"))
# create_time() is left out: psutil reads it once when the Process is made, on every platform.
for method in ("ppid", "num_threads", "cpu_times"):
    check(f"{method}() after the process exited raises NoSuchProcess",
          lambda m=method: expect_no_such_process(m))
check("process_iter() while processes exit", process_iter_churn)
print(f"# {sum(results)} PASS / {len(results) - sum(results)} FAIL")
sys.exit(0 if all(results) else 1)
