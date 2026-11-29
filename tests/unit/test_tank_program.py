# SPDX-License-Identifier: GPL-3.0-only
"""Tank program: generated files are current, and the ST and ladder versions both implement
the hysteresis + stop input + alarm logic from the PRD (checked against a reference model)."""
import importlib.util
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

TANK = Path(__file__).resolve().parents[2] / "demo" / "tank"
NS = {"p": "http://www.plcopen.org/xml/tc6_0201"}
_spec = importlib.util.spec_from_file_location("tank_generate", TANK / "generate.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def reference(state, level, stop, t):
    """PRD 4.7: pump on below LOW, off above HIGH, forced off by stop; alarm above ALARM."""
    pump = state["pump"]
    if level < t["LOW_LEVEL"]:
        pump = True
    if level > t["HIGH_LEVEL"] or stop:
        pump = False
    return {"pump": pump, "alarm": level > t["ALARM_LEVEL"]}


def st_scan(body, state):
    """Run the four ST assignments of the program body as Python (enough for this BOOL/INT logic)."""
    for stmt in filter(None, (s.strip() for s in body.split(";"))):
        target, expr = (x.strip() for x in stmt.split(":=", 1))
        expr = re.sub(r"\bAND\b", "and", re.sub(r"\bOR\b", "or", re.sub(r"\bNOT\b", "not", expr)))
        state[target] = bool(eval(expr, {}, dict(state)))  # noqa: S307 - generated text, fixed grammar


class LadderXml:
    """Power-flow evaluator for the PLCopen LD subset the generator emits."""

    def __init__(self, path):
        root = ET.parse(path).getroot()
        pou = root.find(".//p:pou", NS)
        self.ld = pou.find("p:body/p:LD", NS)
        self.vars = {v.get("name"): v for v in pou.iterfind("p:interface/p:localVars/p:variable", NS)}
        self.nodes = {el.get("localId"): el for el in self.ld}
        self.coils = sorted(self.ld.iterfind("p:coil", NS), key=lambda c: int(c.get("localId")))

    def initial(self):
        out = {}
        for name, v in self.vars.items():
            sv = v.find("p:initialValue/p:simpleValue", NS)
            out[name] = int(sv.get("value")) if sv is not None else False
        return out

    def _power_in(self, point, state):
        return any(self._out(c.get("refLocalId"), c.get("formalParameter"), state)
                   for c in point.iterfind("p:connection", NS))

    def _out(self, lid, param, state):
        el = self.nodes[lid]
        tag = el.tag.split("}")[1]
        if tag == "leftPowerRail":
            return True
        if tag == "inVariable":
            expr = el.find("p:expression", NS).text
            return state[expr] if expr in state else int(expr)
        if tag == "contact":
            value = bool(state[el.find("p:variable", NS).text])
            if el.get("negated") == "true":
                value = not value
            return self._power_in(el.find("p:connectionPointIn", NS), state) and value
        if tag == "block":
            ins = {v.get("formalParameter"): v.find("p:connectionPointIn", NS)
                   for v in el.iterfind("p:inputVariables/p:variable", NS)}
            en = self._power_in(ins["EN"], state)
            a, b = (self._value(ins[k], state) for k in ("IN1", "IN2"))
            ops = {"LT": a < b, "GT": a > b}
            return en and ops[el.get("typeName")] if param == "OUT" else en
        raise AssertionError(f"unexpected LD element {tag}")

    def _value(self, point, state):
        (conn,) = point.iterfind("p:connection", NS)
        return self._out(conn.get("refLocalId"), conn.get("formalParameter"), state)

    def scan(self, state):
        for coil in self.coils:  # rung order; later rungs see earlier coils of the same scan
            state[coil.find("p:variable", NS).text] = self._power_in(coil.find("p:connectionPointIn", NS), state)


class TankProgramTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = gen.load_spec()
        cls.t = {k: v["value"] for k, v in cls.spec["thresholds"].items()}

    def sweep(self):
        """Fill, drain, overshoot past the alarm, and stop input pulses at every level band."""
        t = self.t
        levels = list(range(0, 1001, 25)) + list(range(1000, -1, -25))
        levels += [t["LOW_LEVEL"] - 1, t["LOW_LEVEL"], t["HIGH_LEVEL"], t["HIGH_LEVEL"] + 1,
                   t["ALARM_LEVEL"], t["ALARM_LEVEL"] + 1, t["LOW_LEVEL"] - 1]
        return [(lv, i % 7 == 3) for i, lv in enumerate(levels)]

    def test_generated_files_are_current(self):
        self.assertEqual(gen.main(["--check"]), 0)

    def test_st_matches_reference(self):
        body = gen.st_body(self.spec)
        state = {"pump": False, "alarm": False, "low_req": False, "high_req": False, **self.t}
        ref = {"pump": False}
        for level, stop in self.sweep():
            state.update(level=level, stop_input=stop)
            st_scan(body, state)
            ref = reference(ref, level, stop, self.t)
            self.assertEqual((state["pump"], state["alarm"]), (ref["pump"], ref["alarm"]), (level, stop))

    def test_ladder_matches_reference(self):
        ladder = LadderXml(TANK / "editor" / "tank-ladder.xml")
        self.assertEqual(len(list(ladder.ld.iterfind("p:leftPowerRail", NS))), 4)
        state = ladder.initial()
        ref = {"pump": False}
        for level, stop in self.sweep():
            state.update(level=level, stop_input=stop)
            ladder.scan(state)
            ref = reference(ref, level, stop, self.t)
            self.assertEqual((state["pump"], state["alarm"]), (ref["pump"], ref["alarm"]), (level, stop))

    def test_hysteresis_holds_between_thresholds(self):
        state, mid = {"pump": False}, (self.t["LOW_LEVEL"] + self.t["HIGH_LEVEL"]) // 2
        state = reference(state, self.t["LOW_LEVEL"] - 1, False, self.t)
        self.assertTrue(reference(state, mid, False, self.t)["pump"])
        self.assertFalse(reference({"pump": False}, mid, False, self.t)["pump"])

    def test_io_addresses_agree_across_outputs(self):
        ladder = LadderXml(TANK / "editor" / "tank-ladder.xml")
        st = (TANK / "st" / "tank.st").read_text()
        pou = (TANK / "editor" / "tank-st" / "pous" / "programs" / "tank.st").read_text()
        for name, io in self.spec["io"].items():
            self.assertEqual(ladder.vars[name].get("address"), io["address"])
            self.assertIn(f"{name} AT {io['address']} : {io['type']};", st)
            self.assertIn(f"{name} : {io['type']} AT {io['address']};", pou)
        project = json.loads((TANK / "editor" / "tank-st" / "project.json").read_text())
        task = project["data"]["configuration"]["resource"]["tasks"][0]
        self.assertEqual(task["interval"], f"T#{self.spec['task']['interval_ms']}ms")

    def test_wording_rules(self):
        banned = re.compile(r"e-?stop|emergency|safety", re.I)
        # program.zip is the Editor's own output (STruC++ headers mention "real-time safety" in code
        # comments); it is pinned by MANIFEST.txt, which is checked here like every other text file.
        for path in TANK.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".zip":
                self.assertIsNone(banned.search(path.read_text()), path.name)
        for rel in ("st/tank.st", "editor/tank-ladder.xml"):
            self.assertIn("not for controlling real machinery", (TANK / rel).read_text())

    def test_every_located_address_has_a_producer(self):
        """Editor v4.3.3+ refuses a build when a located variable has nothing behind it (ADR 0004)."""
        data = json.loads((TANK / "editor" / "tank-st" / "project.json").read_text())["data"]
        produced = {point["iecLocation"]
                    for device in data["remoteDevices"] if device["protocol"] == "modbus-tcp"
                    for group in device["modbusTcpConfig"]["ioGroups"] for point in group["ioPoints"]}
        server = next(s["modbusSlaveConfig"] for s in data["servers"] if s["protocol"] == "modbus-tcp")
        self.assertTrue(server["enabled"])
        qx_bits = server["bufferMapping"]["coils"]["qxBits"]
        for name, io in self.spec["io"].items():
            address = io["address"]
            if address.startswith("%I"):
                self.assertIn(address, produced, name)
            else:
                byte, bit = (int(x) for x in address[3:].split("."))
                self.assertLess(8 * byte + bit, qx_bits, name)
        plant = self.spec["fieldbus"]["plant"]
        device = data["remoteDevices"][0]["modbusTcpConfig"]
        self.assertEqual((device["host"], device["port"]), (plant["host"], plant["port"]))

    def test_missing_fieldbus_rejected(self):
        bad = json.loads((TANK / "program.json").read_text())
        del bad["fieldbus"]["plant"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "program.json"
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                gen.load_spec(path)

    def test_bad_thresholds_rejected(self):
        bad = json.loads((TANK / "program.json").read_text())
        bad["thresholds"]["LOW_LEVEL"]["value"] = 900
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "program.json"
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                gen.load_spec(path)


if __name__ == "__main__":
    unittest.main()
