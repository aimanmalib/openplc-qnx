#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""The tank side of the T4 soak on the QNX target: plant.py --io modbus for the whole run.

scripts/qnx-t4.sh runs this as the login user while it watches the runtime from the host. Once a
second it reads the plant's level and the PLC's outputs (Modbus, as modbus-scenarios.py does) and
prints one line per window: did the PLC switch the pump both ways, did the level stay inside the
thresholds plus a margin, did the alarm stay off, did both Modbus servers answer every sample.
States and counts of samples only; no timing figures are measured (PRD M1).

  soak.py --seconds 1800 --window 300

Exit 1 when any window fails or plant.py exits. Educational prototype, not for controlling real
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


def verdict(window, lo, hi):
    """(ok, text) for one window: {"on", "off", "alarm", "missed", "levels"} counted by samples."""
    lv = window["levels"]
    problems = []
    if not (window["on"] and window["off"]):
        problems.append("pump not seen both on and off")
    if not lv or min(lv) < lo or max(lv) > hi:
        problems.append(f"level left {lo}..{hi}")
    if window["alarm"]:
        problems.append(f"alarm on in {window['alarm']} samples")
    if window["missed"]:
        problems.append(f"{window['missed']} samples without an answer")
    span = f"{min(lv)}..{max(lv)}" if lv else "?"
    text = (f"pump on {window['on']} / off {window['off']} samples, level {span}, "
            f"alarm {window['alarm']}, missed {window['missed']}")
    return not problems, text + ("" if not problems else " -- " + "; ".join(problems))


def new_window():
    return {"on": 0, "off": 0, "alarm": 0, "missed": 0, "levels": []}


def look(io, window):
    out, level = io.read_outputs(), io.read_level()
    if out is None or level is None:
        window["missed"] += 1
        return
    window["on" if out["pump"] else "off"] += 1
    window["alarm"] += 1 if out["alarm"] else 0
    window["levels"].append(level)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--python", default=sys.executable, help="interpreter for plant.py")
    ap.add_argument("--seconds", type=int, default=1800)
    ap.add_argument("--window", type=int, default=300, help="samples per reported window")
    ap.add_argument("--low", type=int, default=300)
    ap.add_argument("--high", type=int, default=800)
    ap.add_argument("--margin", type=int, default=100)
    args = ap.parse_args(argv)
    lo, hi = args.low - args.margin, args.high + args.margin

    io = tankio.ModbusIo(tankio.load_settings())
    plant = subprocess.Popen([args.python, "plant.py", "--io", "modbus"], cwd=TANK,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    fails, n = 0, 0
    try:
        time.sleep(3)
        io.set_stop(False)
        window = new_window()
        for i in range(1, args.seconds + 1):
            if plant.poll() is not None:
                print(f"FAIL plant.py exited: {plant.stdout.read().strip()}", flush=True)
                return 1
            look(io, window)
            if i % args.window == 0 or i == args.seconds:
                n += 1
                ok, text = verdict(window, lo, hi)
                fails += 0 if ok else 1
                print(f"{'PASS' if ok else 'FAIL'} window {n}: {text}", flush=True)
                window = new_window()
            time.sleep(1)
    finally:
        io.close()
        plant.terminate()
        try:
            plant.wait(timeout=5)
        except subprocess.TimeoutExpired:
            plant.kill()
    print(f"tank-soak: {'PASS' if fails == 0 else 'FAIL'} ({n} windows, {fails} failed)", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
