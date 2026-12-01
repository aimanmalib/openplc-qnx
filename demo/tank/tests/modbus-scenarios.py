#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""The tank demo through Modbus TCP on the QNX target (stretch R2: the modbus_master plugin).

Needs the full tank program RUNNING with modbus_master enabled and qnx_resmgr off, so Modbus is
the PLC's only input path. scripts/qnx-tank-modbus.sh uploads that program and runs this as the
login user (stdlib only, no root).

  plant.py --io modbus serves the level (%IW0) and the stop input (%IX0.3) on 127.0.0.1:5020;
  the PLC's modbus_master plugin polls them; the PLC's outputs are read back from the runtime's
  own Modbus server (modbus_slave, port 502).

  normal   the PLC switches the pump on and off and keeps the level between its thresholds
  stop     the stop input is set on the plant's server: the PLC can only see it through the
           master, and it holds the pump off; cleared, the PLC runs the pump again

Prints PASS/FAIL/INFO lines; exit 1 on any FAIL. Educational prototype, not for controlling real
machinery.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

TANK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TANK))
import tankio  # noqa: E402


class Checks:
    def __init__(self):
        self.fails = 0

    def record(self, ok, text):
        print(("PASS " if ok else "FAIL ") + text, flush=True)
        self.fails += 0 if ok else 1


def sample(io, seconds):
    """One look per second: pump on/off counts, level range, alarm count, first/last level."""
    s = {"on": 0, "off": 0, "alarm": 0, "none": 0, "levels": []}
    for _ in range(seconds):
        out = io.read_outputs()
        level = io.read_level()
        if out is None or level is None:
            s["none"] += 1
        else:
            s["on" if out["pump"] else "off"] += 1
            s["alarm"] += 1 if out["alarm"] else 0
            s["levels"].append(level)
        time.sleep(1)
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--python", default=sys.executable, help="interpreter for plant.py")
    ap.add_argument("--normal-s", type=int, default=60)
    ap.add_argument("--low", type=int, default=300)
    ap.add_argument("--high", type=int, default=800)
    ap.add_argument("--margin", type=int, default=100)
    args = ap.parse_args(argv)

    settings = tankio.load_settings()
    io = tankio.ModbusIo(settings)  # a client of both servers: the plant and the runtime
    checks = Checks()
    print("## tank: plant.py --io modbus on the target", flush=True)
    plant = subprocess.Popen([args.python, "plant.py", "--io", "modbus"], cwd=TANK,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(3)
        if plant.poll() is not None:
            checks.record(False, f"plant.py exited: {plant.stdout.read().strip()}")
            return 1
        print("INFO plant started; Modbus server on port", settings["modbus"]["plant_port"], flush=True)
        io.set_stop(False)

        s = sample(io, args.normal_s)
        lo, hi = args.low - args.margin, args.high + args.margin
        lv = s["levels"]
        checks.record(s["on"] > 0 and s["off"] > 0,
                      f"normal: pump seen on ({s['on']} samples) and off ({s['off']} samples)")
        checks.record(bool(lv) and min(lv) >= lo and max(lv) <= hi,
                      f"normal: level stayed in {lo}..{hi} ({min(lv, default='?')}..{max(lv, default='?')})")
        checks.record(s["alarm"] == 0, "normal: alarm output stayed off")
        checks.record(s["none"] == 0, f"normal: both Modbus servers answered every sample (missed {s['none']})")

        print("## stop input set on the plant's Modbus server (the PLC reads it through modbus_master)",
              flush=True)
        checks.record(io.set_stop(True), "stop: input written to the plant")
        time.sleep(2)
        s = sample(io, 10)
        lv = s["levels"]
        checks.record(s["on"] == 0 and s["off"] > 0, f"stop: pump stayed off ({s['on']} samples on)")
        checks.record(len(lv) > 1 and (lv[-1] < lv[0] or lv[-1] == 0),
                      f"stop: level fell ({lv[0] if lv else '?'} -> {lv[-1] if lv else '?'})")
        io.set_stop(False)
        s = sample(io, 20)
        checks.record(s["on"] > 0, "stop: input cleared, the PLC ran the pump again")
    finally:
        io.set_stop(False)
        io.close()
        plant.terminate()
        try:
            plant.wait(timeout=5)
        except subprocess.TimeoutExpired:
            plant.kill()
    print(f"modbus-scenarios: {'PASS' if checks.fails == 0 else 'FAIL'} ({checks.fails} failed)", flush=True)
    return 1 if checks.fails else 0


if __name__ == "__main__":
    sys.exit(main())
