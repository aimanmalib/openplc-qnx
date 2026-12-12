# SPDX-License-Identifier: GPL-3.0-only
"""Scan and late-scan counts from the OpenPLC runtime's own scan counter (ADR 0050).

The runtime counts every scan of each task and every scan that ended after its next cycle was due
(scan_cycle_manager.c, the `scan_count` and `overruns` fields of GET /api/status?include_stats=true).
This helper reads those two counters only, summed over the program's tasks, and prints them as
"SCANS LATE". The REST reply also carries scan and cycle times; they are dropped here and never
printed (QDL 4.6(i)). cpu-hog.sh calls `read` before and after each stretch and prints the
difference as "late scans: N of M".

    scan_stats.py read --port 8443        # bearer token in the STATS_TOKEN environment variable
    scan_stats.py diff "S0 L0" "S1 L1"    # prints "N of M" (late scans of all scans in between)

Python standard library only. Educational prototype, not for controlling real machinery.
"""
import argparse
import json
import os
import ssl
import sys
import urllib.request

COUNTERS = ("scan_count", "overruns")


class StatsError(ValueError):
    """The reply holds no usable scan counters."""


def counts(body):
    """(scans, late) summed over every task of a /api/status?include_stats=true reply."""
    if isinstance(body, (bytes, str)):
        try:
            body = json.loads(body)
        except ValueError as err:
            raise StatsError("the reply is not JSON") from err
    tasks = body.get("timing_stats", {}).get("tasks") if isinstance(body, dict) else None
    if not tasks:
        raise StatsError("the reply has no timing_stats tasks")
    scans = late = 0
    for task in tasks:
        values = [task.get(k) for k in COUNTERS]
        if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in values):
            raise StatsError("task %r has no whole scan counters" % task.get("name"))
        scans += values[0]
        late += values[1]
    return scans, late


def parse_pair(text):
    parts = text.split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise StatsError("expected 'SCANS LATE', got %r" % text)
    return int(parts[0]), int(parts[1])


def delta(before, after):
    """(late, scans) between two readings; a counter that went down means the runtime restarted."""
    (s0, l0), (s1, l1) = before, after
    if s1 < s0 or l1 < l0:
        raise StatsError("the counters went down: the runtime restarted between the readings")
    return l1 - l0, s1 - s0


def read(port, token, timeout):
    req = urllib.request.Request("https://127.0.0.1:%d/api/status?include_stats=true" % port,
                                 headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()) as resp:
        return counts(resp.read())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("--port", type=int, required=True)
    r.add_argument("--timeout", type=float, default=10.0)
    d = sub.add_parser("diff")
    d.add_argument("before")
    d.add_argument("after")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "read":
            token = os.environ.get("STATS_TOKEN", "")
            if not token:
                raise StatsError("no STATS_TOKEN in the environment")
            print("%d %d" % read(a.port, token, a.timeout))
        else:
            print("%d of %d" % delta(parse_pair(a.before), parse_pair(a.after)))
    except (StatsError, OSError) as err:
        print("scan_stats: %s" % err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
