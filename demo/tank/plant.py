#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tank plant simulator (stdlib only). Educational prototype, not for controlling real machinery.

The tank drains at a constant rate; while the PLC runs the pump (%QX0.0) it fills. Every tick the
plant reads the pump output and writes the new level to %IW0. Settings: `tank.toml` [plant].

  python3 plant.py --io modbus   # serve the PLC's inputs on Modbus TCP (Linux reference, QNX)
  python3 plant.py               # --io devfs: through /dev/openplc (qnx_resmgr plugin)
"""
import argparse
import threading
import time

import modbus
import tankio


def step(level, pump_on, dt_s, cfg):
    """Next level after dt_s seconds, clamped to 0..max_level."""
    rate = (cfg["pump_inflow_per_s"] if pump_on else 0) - cfg["outflow_per_s"]
    return max(0.0, min(float(cfg["max_level"]), level + rate * dt_s))


def run(io, cfg, ticks=None, clock=time.monotonic, sleep=time.sleep, outputs=None):
    """outputs: callable giving the outputs each tick (default io.read_outputs; main() passes
    tankio.read_outputs, which holds them safe while the watchdog has tripped)."""
    outputs = outputs or io.read_outputs
    level = float(cfg["start_level"])
    dt = cfg["tick_ms"] / 1000
    io.write_level(round(level))
    last, n = clock(), 0
    while ticks is None or n < ticks:
        sleep(dt)
        now = clock()
        out = outputs() or {}
        level = step(level, out.get("pump", False), now - last, cfg)
        io.write_level(round(level))
        last, n = now, n + 1
    return level


def main(argv=None):
    parser = argparse.ArgumentParser(description="tank plant simulator")
    parser.add_argument("--io", choices=["devfs", "modbus"], default="devfs")
    parser.add_argument("--config", help="settings file (default: tank.toml next to this script)")
    args = parser.parse_args(argv)
    settings = tankio.load_settings(args.config)
    if args.io == "devfs":
        io = tankio.DevfsIo(settings)
    else:
        image = modbus.PlantImage()
        cfg = settings["modbus"]
        server = modbus.make_server(cfg["plant_host"], cfg["plant_port"], image)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        io = tankio.ModbusIo(settings, image=image)
        print(f"plant: Modbus server on {cfg['plant_host']}:{cfg['plant_port']}", flush=True)
    print(f"plant: running, io={args.io}", flush=True)
    try:
        run(io, settings["plant"], outputs=lambda: tankio.read_outputs(io, settings))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
