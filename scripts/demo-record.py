#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Record the tank page's readings for the hosted replay (slice L8, ADR 0059).

    scripts/demo-record.py URL OUT --samples N [--every S] [--stop-from A --stop-to B]

Asks URL/api/tank (demo/tank/web.py, on the QNX target through the tunnel of scripts/qnx-demo-record.sh)
once per step and writes OUT as JSON Lines: one header line, then one line per reading with the sample
number and the values the page shows. No clock and no ages are kept (QDL 4.6(i)): the replay steps
through the readings by number. Between readings A and B the stop input is held through /api/stop, so the
recording shows the PLC forcing the pump off. Prints one PASS or FAIL line per check, and a count.
Python standard library only. Educational prototype, not for controlling real machinery.
"""
import argparse
import json
import sys
import time
import urllib.request

FIELDS = ("level", "stop", "pump", "alarm", "runtime")


def clean(state):
    """The values of one /api/tank answer the replay shows; times and ages are dropped."""
    out = {k: state.get(k) for k in FIELDS}
    wd = state.get("watchdog")
    out["watchdog"] = {"state": wd.get("state"), "safe": wd.get("safe") is True} if isinstance(wd, dict) else None
    adv = state.get("advisor")
    out["advisor"] = ({"key": adv.get("key"), "text": adv.get("text"), "source": adv.get("source")}
                      if isinstance(adv, dict) else None)
    return out


def checks(rows, stop_from, stop_to):
    """[(ok, pass text, fail text)] over the recorded rows."""
    held = [r for r in rows if stop_from <= r["n"] < stop_to]
    free = [r for r in rows if not stop_from <= r["n"] < stop_to]
    answered = [r for r in rows if isinstance(r["level"], int)]
    out = [
        (len(answered) == len(rows), f"the page answered {len(answered)} of {len(rows)} readings",
         f"the page answered {len(answered)} of {len(rows)} readings"),
        (all(r["runtime"] == "RUNNING" for r in rows), "the PLC read RUNNING in every reading",
         "the PLC was not RUNNING in every reading"),
        (any(r["pump"] is True for r in free) and any(r["pump"] is False for r in free),
         "the pump ran and stopped on its own outside the stop", "the pump did not cycle outside the stop"),
        (all(r["watchdog"] and r["watchdog"]["state"] == "armed" and not r["watchdog"]["safe"] for r in rows),
         "the watchdog read armed and not safe in every reading", "the watchdog was not armed in every reading"),
        (any(r["advisor"] and r["advisor"]["text"] for r in rows), "the advisor's sentence is in the recording",
         "no advisor sentence in the recording"),
    ]
    if held:
        on = [r for r in held if r["stop"] is True]
        out.append((len(on) == len(held) and all(r["pump"] is False for r in held[1:]),
                    "while the stop input was held the pump read off",
                    "the pump read on while the stop input was held"))
    return out


def call(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {},
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("url")
    p.add_argument("out")
    p.add_argument("--samples", type=int, required=True)
    p.add_argument("--every", type=float, default=1.0, help="seconds between readings (not recorded)")
    p.add_argument("--stop-from", type=int, default=-1)
    p.add_argument("--stop-to", type=int, default=-1)
    p.add_argument("--kind", default="normal")
    a = p.parse_args(argv)
    base = a.url.rstrip("/")
    rows = []
    for n in range(a.samples):
        if n == a.stop_from:
            call(base + "/api/stop", {"on": True})
        if n == a.stop_to:
            call(base + "/api/stop", {"on": False})
        try:
            rows.append(dict(n=n, **clean(call(base + "/api/tank"))))
        except (OSError, ValueError):
            rows.append(dict(n=n, **clean({})))
        time.sleep(a.every)
    if a.stop_to >= a.samples:
        call(base + "/api/stop", {"on": False})
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(json.dumps({"kind": a.kind, "readings": len(rows), "stop_from": a.stop_from,
                            "stop_to": a.stop_to}) + "\n")
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    results = checks(rows, a.stop_from, a.stop_to)
    for ok, yes, no in results:
        print(("PASS " + yes) if ok else ("FAIL " + no))
    passed = sum(1 for ok, _, _ in results if ok)
    print(f"recorded {len(rows)} readings: {passed} of {len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
