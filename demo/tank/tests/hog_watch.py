# SPDX-License-Identifier: GPL-3.0-only
"""The loaded stretch of cpu-hog.sh (ADR 0045), in one process that needs no pipe.

While the hog runs, every server at priority 10 gets no CPU, the QSTI `pipe` manager included, so a
shell `$(...)` stalls until the hog ends. This observer runs at the caller's priority (above the
hog), starts the hog with posix_spawn, and only reads files, sends HTTPS and sleeps. Its lines are
printed when it ends, in the PASS/FAIL form of scenario-lib.sh. States only, no times (QDL 4.6(i)).
Python standard library only. Educational prototype, not for controlling real machinery.
"""
import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

# Each hog writes "pid priority" to its file, then spins until its time is up. It ends by itself,
# so a lost session cannot leave the target loaded.
HOG = """import os, sys, time
prio = os.sched_getparam(0).sched_priority
with open(sys.argv[2], "w") as f:
    f.write("%d %d" % (os.getpid(), prio))
end = time.monotonic() + float(sys.argv[1])
while time.monotonic() < end:
    pass
"""


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return "?"


def status(devfs):
    out = {}
    for line in read(os.path.join(devfs, "status")).splitlines():
        k, _, v = line.partition("=")
        out[k] = v
    return out


def wd_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def web(port, wait):
    try:
        urllib.request.urlopen("https://127.0.0.1:%s/" % port, timeout=wait,
                               context=ssl._create_unverified_context())
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:  # timeout, refused, reset: no answer
        return False


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Report:
    def __init__(self):
        self.lines, self.fails = [], 0

    def check(self, good, ok, bad):
        self.lines.append(("PASS " + ok) if good else ("FAIL " + bad))
        self.fails += 0 if good else 1


def start_hogs(a):
    paths = []
    for n in range(a.n):
        path = os.path.join(a.tmp, "hog.%d" % n)
        os.posix_spawnp("on", ["on", "-p", str(a.prio), a.python, "-c", HOG, str(a.seconds), path],
                        dict(os.environ))
        paths.append(path)
    return paths


def hogs(paths):
    """(pid, priority) of each hog that wrote its file."""
    got = []
    for p in paths:
        parts = read(p).split()
        if len(parts) == 2 and all(x.isdigit() for x in parts):
            got.append((int(parts[0]), int(parts[1])))
    return got


def sample(a, seconds):
    """One reading of /dev/openplc per step. s["rows"] keeps each reading for --record (values only)."""
    s = {"on": 0, "off": 0, "alarm": 0, "notrun": 0, "levels": [], "rows": []}
    for n in range(seconds):
        level, pump, alarm = (read(os.path.join(a.devfs, x)) for x in ("iw/0", "qx/0.0", "qx/0.1"))
        plc = status(a.devfs).get("plc")
        s["rows"].append(row(n, level, pump, alarm, plc))
        if plc != "RUNNING":
            s["notrun"] += 1
        if level.isdigit():
            s["levels"].append(int(level))
        s["on"] += pump == "1"
        s["off"] += pump == "0"
        s["alarm"] += alarm == "1"
        time.sleep(1)
    return s


def row(n, level, pump, alarm, plc):
    """One recorded reading: the sample number and the values read, no clock (QDL 4.6(i))."""
    def num(v):
        return int(v) if v.isdigit() else None
    return {"n": n, "level": num(level), "pump": num(pump), "alarm": num(alarm), "plc": plc or "?"}


def record(path, a, rest_answered, rows):
    """--record: a JSON Lines file, one header line, then one line per reading under the hog.
    Written after the hog has ended, so the loaded stretch only reads files."""
    with open(path, "w") as f:
        f.write(json.dumps({"kind": "hog", "hogs": a.n, "priority": a.prio, "low": a.low, "high": a.high,
                            "rest": "answer" if rest_answered else "no answer"}) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")


def regulates(r, name, s, a):
    lo, hi = a.low - a.margin, a.high + a.margin
    lmin, lmax = (min(s["levels"]), max(s["levels"])) if s["levels"] else (None, None)
    r.check(s["on"] > 0 and s["off"] > 0, "%s: pump seen on and off" % name,
            "%s: pump on=%d off=%d samples" % (name, s["on"], s["off"]))
    r.check(lmin is not None and lmin >= lo and lmax <= hi,
            "%s: level stayed in %d..%d (%s..%s)" % (name, lo, hi, lmin, lmax),
            "%s: level %s..%s outside %d..%d" % (name, lmin, lmax, lo, hi))
    r.check(s["alarm"] == 0, "%s: alarm qx/0.1 stayed 0" % name, "%s: alarm seen" % name)
    r.check(s["notrun"] == 0, "%s: plc RUNNING throughout" % name,
            "%s: plc not RUNNING in %d samples" % (name, s["notrun"]))


def run(a):
    r = Report()
    trips = wd_state(a.wd_state).get("trips")
    paths = start_hogs(a)
    time.sleep(1)
    got = hogs(paths)
    at = [pid for pid, prio in got if prio == a.prio and alive(pid)]
    r.check(len(at) == a.n, "%d hog(s) running at priority %d" % (a.n, a.prio),
            "only %d of %d hog(s) running at priority %d" % (len(at), a.n, a.prio))
    r.lines.append("INFO hog pids: " + " ".join(str(pid) for pid in at))  # for scripts/kev_count.py
    rest = web(a.port, a.web_wait)
    r.check(not rest, "the REST server gets no CPU: no HTTPS answer while the hog runs",
            "the REST server still answered: the hog does not cover every CPU")
    c1 = int(status(a.devfs).get("cycles", "0") or 0)
    s = sample(a, a.sample)
    c2 = int(status(a.devfs).get("cycles", "0") or 0)
    regulates(r, "under the hog", s, a)
    r.check(c2 > c1, "scan cycles counted under the hog (the count grew)", "cycles did not grow under the hog")
    r.check(at and all(alive(pid) for pid in at), "the hog still ran when the sample ended",
            "the hog ended before the sample did (raise HOG_S)")
    wd = wd_state(a.wd_state)
    r.check(wd.get("state") == "armed" and wd.get("trips") == trips, "watchdog stayed armed, no trip under the hog",
            "watchdog state '%s', trips %s -> %s" % (wd.get("state"), trips, wd.get("trips")))
    for _ in range(a.seconds):  # the hog ends by itself
        if not any(alive(pid) for pid, _ in got):
            break
        time.sleep(1)
    if a.record:
        record(a.record, a, rest, s["rows"])
    return r


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--prio", type=int, required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--seconds", type=int, required=True)
    p.add_argument("--sample", type=int, required=True)
    p.add_argument("--web-wait", type=float, required=True)
    p.add_argument("--port", required=True)
    p.add_argument("--devfs", required=True)
    p.add_argument("--wd-state", required=True)
    p.add_argument("--tmp", required=True)
    p.add_argument("--low", type=int, required=True)
    p.add_argument("--high", type=int, required=True)
    p.add_argument("--margin", type=int, required=True)
    p.add_argument("--python", default=sys.executable)
    p.add_argument("--record", help="write each reading under the hog to this JSON Lines file")
    a = p.parse_args(argv)
    r = run(a)
    print("\n".join(r.lines))
    return 1 if r.fails else 0


if __name__ == "__main__":
    sys.exit(main())
