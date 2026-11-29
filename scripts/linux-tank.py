#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run the tank demo on the Linux reference runtime and write results/linux/tank-demo.md.

Linux reference only: no QNX software is involved. A throwaway container runs the upstream runtime
(pinned tag) with the tank payload and plant.py --io modbus beside it, where the payload's remote
device expects the plant (127.0.0.1:5020). web.py runs on this host against the mapped ports, and
every check reads the tank through web.py's own /api/tank, so the page's data path is what is tested.
  --shots: also take the page screenshots (scripts/tank-shots.py), prefixed by $BROWSER_WRAPPER.
Env: RUNTIME_IMAGE (default openplc-qnx-runtime:<tag>), TANK_REPORT (default results/linux/tank-demo.md).
"""
import argparse
import json
import os
import secrets
import shlex
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from rtclient import Runtime, wait_until, zip_payload  # noqa: E402

TANK = REPO / "demo" / "tank"
PLANT_FILES = ("modbus.py", "tankio.py", "plant.py", "tank.toml", "program.json")


def upstream(key):
    for line in (REPO / "UPSTREAM").read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return "unknown"


def sh(*cmd, check=True):
    return subprocess.run(cmd, check=check, capture_output=True, text=True).stdout.strip()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Checks:
    def __init__(self):
        self.rows = []

    def record(self, name, ok, detail=""):
        self.rows.append((name, bool(ok), str(detail)))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)
        return ok


def tank(base):
    with urllib.request.urlopen(base + "/api/tank", timeout=5) as r:
        return json.load(r)


def set_stop(base, on):
    req = urllib.request.Request(base + "/api/stop", data=json.dumps({"on": on}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


def watch(base, seconds, until, trace):
    """Poll /api/tank every 0.25 s until `until(state)` or the time is up; keep a trace."""
    def probe():
        state = tank(base)
        trace.append((round(time.monotonic(), 2), state))
        return state if until(state) else None
    return wait_until(seconds, 0.25, probe)


def turned(base, trace, on, seconds=40):
    """Wait for the pump to switch to `on`; the lowest (on) or highest (off) level seen just before it."""
    start = len(trace)
    watch(base, seconds, lambda s: s["pump"] is (not on), trace)
    switched = watch(base, seconds, lambda s: s["pump"] is on, trace)
    if not switched:
        return None
    levels = [s["level"] for _, s in trace[start:] if s["level"] is not None]
    return min(levels[-12:]) if on else max(levels[-12:])


def scenario(base, checks, trace):
    checks.record("web: runtime status RUNNING", watch(base, 20, lambda s: s["runtime"] == "RUNNING", trace),
                  tank(base)["runtime"])
    # The page polls; a sample every 0.25 s sees each switch within a few level units (tank.toml rates).
    lowest = turned(base, trace, on=True)
    checks.record("pump starts at the low mark (300): lowest level seen before it starts", lowest is not None and lowest < 310,
                  lowest)
    highest = turned(base, trace, on=False)
    checks.record("level rises while the pump runs; it stops at the high mark (800): highest level seen",
                  highest is not None and highest > 790 and highest > (lowest or 0), highest)
    checks.record("stop input set through the page API", set_stop(base, True) == {"stop": True})
    held = watch(base, 30, lambda s: s["level"] < 250, trace)
    window = [s for _, s in trace[-200:] if s.get("stop")]
    checks.record("stop input held: pump stays off below the low mark", held and not any(s["pump"] for s in window[4:]),
                  held and held["level"])
    checks.record("stop input released through the page API", set_stop(base, False) == {"stop": False})
    back = watch(base, 10, lambda s: s["pump"], trace)
    checks.record("pump runs again after release", back, back and back["level"])
    checks.record("alarm stays off below the alarm mark (950)", not any(s["alarm"] for _, s in trace if s["level"] is not None
                                                                         and s["level"] < 950))


def report(checks, trace, uname, out):
    passed = sum(ok for _, ok, _ in checks.rows)
    t0 = trace[0][0] if trace else 0
    lines = ["# Tank demo, Linux reference runtime (not QNX)", "",
             "Educational prototype, not for controlling real machinery.", "",
             f"- uname: `{uname}`", f"- upstream: `{upstream('tag')} {upstream('commit')}`",
             f"- repo: `{sh('git', '-C', str(REPO), 'rev-parse', 'HEAD')}`",
             f"- generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
             "- path: plant.py --io modbus (in the runtime container) -> runtime -> web.py /api/tank (host)", "",
             f"**{passed}/{len(checks.rows)} checks passed.**", "", "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {n} | {'pass' if ok else 'FAIL'} | {d} |" for n, ok, d in checks.rows]
    lines += ["", "Level trace, one sample per 2 s (time from first sample):", "", "| t | level | pump | stop | alarm |",
              "|---|---|---|---|---|"]
    step = max(1, 8)
    for t, s in trace[::step]:
        lines.append(f"| {round(t - t0):>3} s | {s['level']} | {s['pump']} | {s['stop']} | {s['alarm']} |")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    return passed == len(checks.rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shots", action="store_true", help="take the page screenshots into docs/img/")
    args = parser.parse_args(argv)
    image = os.environ.get("RUNTIME_IMAGE", f"openplc-qnx-runtime:{upstream('tag')}")
    out = Path(os.environ.get("TANK_REPORT", REPO / "results" / "linux" / "tank-demo.md"))
    name = f"openplc-qnx-tank-{os.getpid()}"
    web_proc = None
    checks, trace = Checks(), []
    try:
        sh("docker", "run", "-d", "--name", name, "-p", "127.0.0.1::8443", "-p", "127.0.0.1::502",
           "-p", "127.0.0.1::5020", image)
        port = lambda p: sh("docker", "port", name, f"{p}/tcp").splitlines()[0].rsplit(":", 1)[1]  # noqa: E731
        sh("docker", "exec", name, "mkdir", "-p", "/tmp/tank")
        for f in PLANT_FILES:
            sh("docker", "cp", str(TANK / f), f"{name}:/tmp/tank/{f}")
        sh("docker", "exec", "-d", name, "python3", "/tmp/tank/plant.py", "--io", "modbus")
        url = f"https://127.0.0.1:{port(8443)}"
        rt = Runtime(url)
        checks.record("runtime answers /api/version", wait_until(90, 2, rt.version))
        user, password = "tank", secrets.token_urlsafe(18)
        rt.call("POST", "create-user", {"username": user, "password": password})
        _, body = rt.call("POST", "login", {"username": user, "password": password})
        rt.token = body.get("access_token") if isinstance(body, dict) else None
        rt.upload(zip_payload(TANK / "payload" / "program.zip"))
        compiled = rt.wait_compiled(240)
        checks.record("payload compiled", compiled.get("status") == "SUCCESS", compiled.get("status"))
        rt.call("GET", "start-plc")
        checks.record("runtime status RUNNING", rt.wait_status("RUNNING", 30), rt.status())
        web_port = free_port()
        env = dict(os.environ, OPENPLC_USER=user, OPENPLC_PASSWORD=password)
        web_proc = subprocess.Popen([sys.executable, str(TANK / "web.py"), "--io", "modbus", "--port", str(web_port),
                                     "--plant", f"127.0.0.1:{port(5020)}", "--runtime", f"127.0.0.1:{port(502)}",
                                     "--runtime-url", url], env=env, stdout=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{web_port}"
        checks.record("web.py serves the page", wait_until(15, 0.5, lambda: _page_ok(base)))
        scenario(base, checks, trace)
        if args.shots:
            wrapper = shlex.split(os.environ.get("BROWSER_WRAPPER", ""))
            rc = subprocess.run([*wrapper, sys.executable, str(REPO / "scripts" / "tank-shots.py"), base,
                                 str(REPO / "docs" / "img")]).returncode
            checks.record("page screenshots and width checks", rc == 0, f"exit {rc}")
        uname = sh("docker", "exec", name, "uname", "-a", check=False) or "unavailable"
        ok = report(checks, trace, uname, out)
        print(f"wrote {out}", file=sys.stderr)
        return 0 if ok else 1
    finally:
        if web_proc:
            web_proc.terminate()
            web_proc.wait(10)
        subprocess.run(["docker", "rm", "-fv", name], capture_output=True)


def _page_ok(base):
    try:
        with urllib.request.urlopen(base + "/", timeout=3) as r:
            return True if r.status == 200 else None
    except OSError:
        return None


if __name__ == "__main__":
    sys.exit(main())
