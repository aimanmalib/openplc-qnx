#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""T3, the end-to-end test of a running OpenPLC Runtime v4 with the tank program (stdlib only).

  python3 tests/e2e/t3.py --url https://HOST:8443 --modbus HOST:502 --plant HOST:5020 \
      --payload demo/tank/payload/program.zip --out t3.json

The runtime must be empty (no user yet) unless --admin-file names the lab admin, and its remote
device `plant` must reach the plant stub
(`demo/tank/modbus.py serve`) that --plant points at. Steps: create the first user, log in (JWT),
upload the payload, wait for the compile, start; drive the tank inputs through the stub over Modbus
TCP and read the outputs from the runtime's Modbus server and its debug WebSocket; write a coil the
program does not use; stop and start, and check the program starts again from its initial state.

Every step is one JSON record {id, step, ok, detail}; --out gets them all plus the run facts.
Addresses, thresholds and names come from demo/tank/program.json and the payload, not this file.
Exit 0 only when every step passed.
"""
import argparse
import json
import re
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "demo" / "tank"))
import debugws  # noqa: E402
import modbus  # noqa: E402
from rtclient import Runtime, say, wait_until, zip_payload  # noqa: E402

SETTLE_S = 3.0
HOLD_S = 0.3  # recheck after a few 20 ms cycles


def bit_index(address):
    """%QX0.1 -> 1, %IX1.3 -> 11, %IW0 -> 0."""
    m = re.fullmatch(r"%[IQM][XW](\d+)(?:\.(\d))?", address)
    if not m:
        raise ValueError(f"unsupported address {address}")
    return int(m.group(1)) * 8 + int(m.group(2)) if m.group(2) is not None else int(m.group(1))


def test_levels(thresholds, full_scale=1000):
    low, high, alarm = (thresholds[k]["value"] for k in ("LOW_LEVEL", "HIGH_LEVEL", "ALARM_LEVEL"))
    return {"low": low // 2, "between": (low + high) // 2, "high": (high + alarm) // 2,
            "alarm": alarm + (full_scale - alarm) // 2}


def debug_refs(payload_zip, names):
    """{name: (array, elem, size)} from the payload's debug-map.json (paths like TANK0.LEVEL)."""
    with zipfile.ZipFile(payload_zip) as zf:
        leaves = json.loads(zf.read("debug-map.json"))["leaves"]
    by_tail = {leaf["path"].rsplit(".", 1)[-1].lower(): leaf for leaf in leaves}
    return {n: (by_tail[n]["arrayIdx"], by_tail[n]["elemIdx"], by_tail[n]["size"]) for n in names}


def payload_md5(payload_zip):
    with zipfile.ZipFile(payload_zip) as zf:
        return json.loads(zf.read("debug-map.json"))["md5"]


def spare_coil(payload_zip, used):
    with zipfile.ZipFile(payload_zip) as zf:
        bits = json.loads(zf.read("conf/modbus_slave.json"))["buffer_mapping"]["coils"]["qx_bits"]
    free = [i for i in range(bits) if i not in used]
    return free[-1] if free else None


def hostport(text):
    host, _, port = text.rpartition(":")
    return host, int(port)


class T3:
    def __init__(self, args):
        self.args = args
        self.steps = []
        self.program = json.loads((REPO / "demo/tank/program.json").read_text())
        io = self.program["io"]
        self.addr = {name: bit_index(spec["address"]) for name, spec in io.items()}
        self.levels = test_levels(self.program["thresholds"])
        self.initial = {k.lower(): v["value"] for k, v in self.program["thresholds"].items()}
        self.refs = debug_refs(args.payload, list(io) + list(self.initial))
        self.rt = Runtime(args.url)
        self.debug = None
        self.order = "little"

    def record(self, step, ok, detail):
        self.steps.append({"id": len(self.steps) + 1, "step": step, "ok": bool(ok), "detail": detail})
        say(f"{'PASS' if ok else 'FAIL'} {step}: {detail}")
        return ok

    # ---- plant and outputs

    def set_inputs(self, level=None, stop=None):
        plant = modbus.Client(*hostport(self.args.plant))
        try:
            if level is not None:
                plant.write_register(self.addr["level"], level)
            if stop is not None:
                plant.write_coil(self.addr["stop_input"], stop)
        finally:
            plant.close()

    def outputs(self):
        """{pump, alarm, level, stop_input} as the runtime's Modbus server publishes them."""
        mb = modbus.Client(*hostport(self.args.modbus))
        try:
            coils = mb.read_coils(0, max(self.addr["pump"], self.addr["alarm"]) + 1)
            inputs = mb.read_discrete_inputs(0, self.addr["stop_input"] + 1)
            level = mb.read_input_registers(self.addr["level"], 1)[0]
        finally:
            mb.close()
        return {"pump": coils[self.addr["pump"]], "alarm": coils[self.addr["alarm"]],
                "level": level, "stop_input": inputs[self.addr["stop_input"]]}

    def settle(self, **want):
        """Outputs once they match `want` (or the last read after SETTLE_S)."""
        last = {}

        def probe():
            last.update(self.outputs())
            return dict(last) if all(last[k] == v for k, v in want.items()) else None

        return wait_until(SETTLE_S, 0.1, probe) or last

    def drive(self, step, want, level=None, stop=None):
        """Set inputs, wait until the runtime publishes them, and check `want` then and a few cycles later."""
        want = dict(want)
        if level is not None:
            want.setdefault("level", level)
        if stop is not None:
            want.setdefault("stop_input", bool(stop))
        self.set_inputs(level=level, stop=stop)
        got = self.settle(**want)
        ok = all(got.get(k) == v for k, v in want.items())
        if ok:
            time.sleep(HOLD_S)
            got = self.outputs()
            ok = all(got.get(k) == v for k, v in want.items())
        return self.record(step, ok, f"inputs level={level} stop_input={stop}; want {want}; got {got}")

    def debug_values(self):
        names = list(self.refs)
        data = self.debug.command(debugws.get_list_command([self.refs[n][:2] for n in names]))
        scan, values = debugws.parse_get_list(data, [self.refs[n][2] for n in names], self.order)
        return scan, dict(zip(names, values))

    def open_debug(self, step):
        try:
            self.debug = debugws.DebugSession(self.args.url, self.rt.token)
            md5, self.order = debugws.parse_md5(self.debug.command(debugws.md5_command()))
        except (debugws.DebugError, OSError) as err:
            return self.record(step, False, f"debug WebSocket: {err}")
        want = payload_md5(self.args.payload)
        return self.record(step, md5 == want, f"GET_MD5 {md5} (payload {want}), byte order {self.order}")

    # ---- the run

    def run(self):
        rt, lv = self.rt, self.levels
        body = wait_until(self.args.ready_timeout, 2, rt.version)
        if not self.record("runtime answers /api/version", body is not None, json.dumps(body)):
            return
        if self.args.admin_file:
            # A lab runtime that already has its admin (scripts/qnx-t3.sh): log in as that admin.
            line = rt.admin(self.args.admin_file)
            if not self.record("log in as the lab admin, JWT issued", rt.token is not None, line):
                return
        else:
            created, logged_in = rt.first_admin()
            self.record("create the first user", created == 201, f"HTTP {created}")
            if not self.record("log in, JWT issued", rt.token is not None, f"HTTP {logged_in}"):
                return
        status, body = rt.upload(zip_payload(self.args.payload))
        if not self.record("upload program.zip", status == 200, f"HTTP {status} {json.dumps(body)[:120]}"):
            return
        body = rt.wait_compiled(self.args.compile_timeout)
        if not self.record("compile on the runtime", body.get("status") == "SUCCESS",
                           f"status={body.get('status')} exit_code={body.get('exit_code')}"):
            return
        rt.call("GET", "start-plc")
        if not self.record("start, status RUNNING", rt.wait_status("RUNNING", 30), rt.status()):
            return
        if not self.open_debug("debug WebSocket: program MD5 matches the payload"):
            return

        self.drive("level below LOW_LEVEL: pump on", {"pump": True}, level=lv["low"], stop=False)
        scan, values = self.debug_values()
        self.record("debug WebSocket reads the variables", values["level"] == lv["low"] and values["pump"] == 1,
                    f"GET_LIST {values}, scan counter {scan}")
        self.drive("level between thresholds: pump stays on", {"pump": True}, level=lv["between"])
        self.drive("level above HIGH_LEVEL: pump off", {"pump": False, "alarm": False}, level=lv["high"])
        self.drive("level between thresholds: pump stays off", {"pump": False}, level=lv["between"])
        self.drive("level above ALARM_LEVEL: alarm on", {"alarm": True, "pump": False}, level=lv["alarm"])
        self.drive("stop input set at low level: pump off", {"pump": False}, level=lv["low"], stop=True)
        self.drive("stop input cleared: pump on", {"pump": True}, stop=False)
        self.write_spare_coil()

        self.stop_start()
        self.debug.close()
        rt.call("GET", "stop-plc")
        self.record("final stop", rt.wait_status("STOPPED", 30), rt.status())

    def force(self, name, value):
        """Write `value` to a program variable through the debug WebSocket (force), or release it."""
        arr, elem, size = self.refs[name]
        raw = b"" if value is None else int(value).to_bytes(size, self.order, signed=True)
        debugws.check_set(self.debug.command(debugws.set_command(arr, elem, value is not None, raw)))

    def stop_start(self):
        """Red-team item P4: after stop then start the program begins again from its initial values.

        The observable is a program variable no input or output touches: the first threshold, changed
        through the debug WebSocket while running. Located outputs are not used here, because the
        first scan after start sees inputs the plant has not refreshed yet."""
        rt, name = self.rt, next(iter(self.initial))
        initial, changed = self.initial[name], self.initial[name] + 1
        self.force(name, changed)
        forced = wait_until(SETTLE_S, 0.1, lambda: True if self.debug_values()[1][name] == changed else None)
        self.force(name, None)
        time.sleep(HOLD_S)
        scan_before, before = self.debug_values()
        self.record(f"debug WebSocket writes {name.upper()}", forced and before[name] == changed,
                    f"forced {changed}, released; reads {before[name]} (initial {initial})")
        self.debug.close()
        rt.call("GET", "stop-plc")
        stopped = rt.wait_status("STOPPED", 30)
        self.record("stop, status STOPPED", stopped, str(stopped))
        rt.call("GET", "start-plc")
        if not self.record("start again, status RUNNING", rt.wait_status("RUNNING", 30), rt.status()):
            return
        if not self.open_debug("debug WebSocket after restart: MD5 still matches"):
            return
        scan_after, after = self.debug_values()
        self.record("stop then start begins from the initial state", after[name] == initial,
                    f"{name.upper()} before stop {before[name]}, after start {after[name]} (initial {initial}); "
                    f"scan counter before {scan_before}, after {scan_after}")

    def write_spare_coil(self):
        coil = spare_coil(self.args.payload, {self.addr["pump"], self.addr["alarm"]})
        if coil is None:
            self.record("Modbus write to a spare coil", False, "no spare coil in the payload's server map")
            return
        mb = modbus.Client(*hostport(self.args.modbus))
        try:
            mb.write_coil(coil, True)
            first = wait_until(SETTLE_S, 0.1, lambda: True if mb.read_coils(coil, 1)[0] else None)
            mb.write_coil(coil, False)
            second = mb.read_coils(coil, 1)[0]
        except modbus.ModbusError as err:
            self.record("Modbus write to a spare coil", False, str(err))
            return
        finally:
            mb.close()
        self.record("Modbus write to a spare coil (FC5, read back FC1)", first is True and second is False,
                    f"coil {coil} (%QX{coil // 8}.{coil % 8}): set -> {bool(first)}, cleared -> {second}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True)
    parser.add_argument("--modbus", required=True, help="HOST:PORT of the runtime's Modbus server")
    parser.add_argument("--plant", required=True, help="HOST:PORT of the plant stub")
    parser.add_argument("--payload", default=str(REPO / "demo/tank/payload/program.zip"))
    parser.add_argument("--out", required=True, help="JSON results file")
    parser.add_argument("--ready-timeout", type=float, default=120)
    parser.add_argument("--compile-timeout", type=float, default=300)
    parser.add_argument("--admin-file", help="lab admin credentials (scripts/rtclient.py Runtime.admin) instead of "
                        "creating the first user, so a runtime that already has users can be tested")
    args = parser.parse_args(argv)
    t3 = T3(args)
    try:
        t3.run()
    except (OSError, modbus.ModbusError, debugws.DebugError) as err:
        t3.record("run finished without an error", False, f"{type(err).__name__}: {err}")
    Path(args.out).write_text(json.dumps({"payload_md5": payload_md5(args.payload), "steps": t3.steps}, indent=1))
    return 0 if t3.steps and all(s["ok"] for s in t3.steps) else 1


if __name__ == "__main__":
    sys.exit(main())
