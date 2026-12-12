# SPDX-License-Identifier: GPL-3.0-only
"""Lab checker (port/qnx/labcheck.py, ADR 0044) and the tank lab file demo/tank/check.toml.

A fake /dev/openplc in a temporary folder: plain files plus a thread that plays the PLC (the tank
program's logic, or a wrong one) and counts cycles in the status file."""
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "port" / "qnx"))
import labcheck  # noqa: E402

LAB = REPO / "demo" / "tank" / "check.toml"
PROGRAM = json.loads((REPO / "demo" / "tank" / "program.json").read_text())
TH = {k: v["value"] for k, v in PROGRAM["thresholds"].items()}


def tank_logic(level, stop, pump):
    """demo/tank/st/tank.st, with the thresholds from program.json."""
    low, high = level < TH["LOW_LEVEL"], level > TH["HIGH_LEVEL"]
    return {"pump": int((low or pump) and not high and not stop), "alarm": int(level > TH["ALARM_LEVEL"])}


def no_hysteresis(level, stop, pump):
    """A student's wrong answer: the pump follows LOW_LEVEL only."""
    return {"pump": int(level < TH["LOW_LEVEL"] and not stop), "alarm": int(level > TH["ALARM_LEVEL"])}


class FakePlc:
    def __init__(self, root, logic=tank_logic, state="RUNNING", scanning=True, plant_level=None):
        self.root, self.logic, self.state, self.scanning = Path(root), logic, state, scanning
        self.plant_level = plant_level  # a second writer of iw/0, once per scan (as plant.py is)
        for d in ("iw", "ix", "qx"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        for f, v in (("iw/0", 650), ("ix/0.3", 0), ("qx/0.0", 1), ("qx/0.1", 0)):
            (self.root / f).write_text(f"{v}\n")
        self.cycles, self.stop_flag = 0, threading.Event()
        self.write_status()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def write_status(self):
        tmp = self.root / "status.tmp"  # the real status file is never seen half written
        tmp.write_text(f"plugin=running\nplc={self.state}\ncycles={self.cycles}\n")
        os.replace(tmp, self.root / "status")

    def read(self, rel):
        try:
            return int((self.root / rel).read_text().strip() or 0)
        except ValueError:  # caught between truncate and write
            return None

    def loop(self):
        while not self.stop_flag.is_set():
            if self.scanning:
                if self.plant_level is not None:
                    (self.root / "iw/0").write_text(f"{self.plant_level}\n")
                level, stop, pump = self.read("iw/0"), self.read("ix/0.3"), self.read("qx/0.0")
                if None not in (level, stop, pump):
                    out = self.logic(level, stop, pump)
                    (self.root / "qx/0.0").write_text(f"{out['pump']}\n")
                    (self.root / "qx/0.1").write_text(f"{out['alarm']}\n")
                    self.cycles += 1
                    self.write_status()
            time.sleep(0.003)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop_flag.set()
        self.thread.join()


# Tests that expect a FAIL wait out the whole settle time, so it is short. Tests that expect every step to
# pass leave the wait as soon as the outputs match; their settle time only has to outlast a starved fake
# PLC thread on a busy host (1 s did not: test_malay_words failed once under the gate's load, 12 Dec).
PASSING_SETTLE_S = 20


def quick_lab(settle_s=1):
    lab = labcheck.load_lab(LAB)
    lab = copy.deepcopy(lab)
    lab["check"]["settle_s"] = settle_s
    lab["check"]["poll_s"] = 0.005
    return lab


def passing_lab():
    return quick_lab(PASSING_SETTLE_S)


def run_checker(root, lang="en", lab=None):
    out = io.StringIO()
    rc = labcheck.Checker(lab or quick_lab(), lang, labcheck.Device(root), out).run()
    return rc, out.getvalue()


class LabFile(unittest.TestCase):
    def test_steps_agree_with_the_tank_program(self):
        """Every step's expect is what tank.st gives, from either pump state before step 1."""
        lab = labcheck.load_lab(LAB)
        for pump0 in (0, 1):
            inputs, pump = {"level": 650, "stop": 0}, pump0
            for i, step in enumerate(lab["step"], 1):
                inputs.update(step.get("set", {}))
                for _ in range(2):  # two scans with the step's inputs, as the checker waits for
                    out = tank_logic(inputs["level"], inputs["stop"], pump)
                    pump = out["pump"]
                for name, want in step["expect"].items():
                    self.assertEqual(out[name], want, f"step {i} {name} (pump before step 1 = {pump0})")

    def test_the_steps_test_each_rule(self):
        """Hysteresis both ways, the stop input and the alarm each get a step that fails without them."""
        lab = labcheck.load_lab(LAB)
        wrong = {
            "no hysteresis": no_hysteresis,
            "stop ignored": lambda lv, st, p: tank_logic(lv, 0, p),
            "no alarm": lambda lv, st, p: dict(tank_logic(lv, st, p), alarm=0),
            "alarm at HIGH_LEVEL": lambda lv, st, p: dict(tank_logic(lv, st, p), alarm=int(lv > TH["HIGH_LEVEL"])),
        }
        for label, logic in wrong.items():
            inputs, pump, caught = {"level": 650, "stop": 0}, 0, False
            for step in lab["step"]:
                inputs.update(step.get("set", {}))
                for _ in range(2):
                    out = logic(inputs["level"], inputs["stop"], pump)
                    pump = out["pump"]
                caught |= any(out[n] != v for n, v in step["expect"].items())
            self.assertTrue(caught, f"no step catches: {label}")

    def test_every_word_and_title_in_english_and_malay(self):
        lab = tomllib.loads(LAB.read_text())
        self.assertEqual(set(lab["words"]["en"]), set(lab["words"]["ms"]))
        for i, step in enumerate(lab["step"], 1):
            self.assertTrue(step["title"].get("en") and step["title"].get("ms"), f"step {i}")
        self.assertEqual((lab["words"]["en"]["pass"], lab["words"]["ms"]["pass"]), ("PASS", "LULUS"))

    def test_signal_files_match_the_tank_settings(self):
        tank = tomllib.loads((REPO / "demo" / "tank" / "tank.toml").read_text())
        lab = tomllib.loads(LAB.read_text())
        self.assertEqual(lab["check"]["devfs"], tank["devfs"]["root"])
        pairs = {"level": "level", "stop": "stop_input", "pump": "pump", "alarm": "alarm"}
        for mine, theirs in pairs.items():
            self.assertEqual(lab["signals"][mine]["file"], tank["signals"][theirs]["devfs"])

    def test_bad_lab_files_exit_2(self):
        bad = {
            "kind": '[check]\n[signals]\na = { file = "x", kind = "both" }\n[[step]]\ntitle = {en="t"}\nexpect = { a = 1 }\n',
            "output set": '[check]\n[signals]\na = { file = "x", kind = "output" }\n[[step]]\ntitle = {en="t"}\nset = { a = 1 }\nexpect = { a = 1 }\n',
            "no steps": '[check]\n[signals]\na = { file = "x", kind = "output" }\n',
        }
        with tempfile.TemporaryDirectory() as tmp:
            for label, text in bad.items():
                p = Path(tmp) / "lab.toml"
                p.write_text(text)
                with self.subTest(label), self.assertRaises(labcheck.LabError):
                    labcheck.load_lab(p)
            self.assertEqual(labcheck.main([str(p), "--devfs", tmp]), 2)
            self.assertEqual(labcheck.main([str(LAB), "--lang", "fr", "--devfs", tmp]), 2)


class AgainstFakePlc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "openplc"
        self.steps = len(labcheck.load_lab(LAB)["step"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_right_program_passes_every_step_and_inputs_are_put_back(self):
        with FakePlc(self.root):
            rc, out = run_checker(self.root, lab=passing_lab())
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("\nPASS step "), self.steps, out)
        self.assertNotIn("FAIL", out)
        self.assertIn(f"{self.steps} of {self.steps} steps passed", out)
        self.assertEqual(((self.root / "iw/0").read_text().strip(), (self.root / "ix/0.3").read_text().strip()),
                         ("650", "0"))

    def test_malay_words(self):
        with FakePlc(self.root):
            rc, out = run_checker(self.root, "ms", lab=passing_lab())
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("\nLULUS langkah "), self.steps, out)
        self.assertIn(f"{self.steps} daripada {self.steps} langkah lulus", out)

    def test_wrong_program_fails_with_want_and_got(self):
        with FakePlc(self.root, logic=no_hysteresis):
            rc, out = run_checker(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("FAIL step 4/", out)
        self.assertIn("want pump=1 alarm=0, got pump=0 alarm=0", out)

    def test_another_writer_is_named_not_blamed_on_the_program(self):
        # The second writer writes once per scan, so it has written before the checker's two-scan wait ends,
        # however the threads are scheduled (a writer thread on its own timer was starved on a busy host).
        with FakePlc(self.root, plant_level=777):
            rc, out = run_checker(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("plant.py", out)
        self.assertNotIn("want pump", out)

    def test_not_running_and_no_device_stop_before_the_steps(self):
        with FakePlc(self.root, state="STOPPED", scanning=False):
            rc, out = run_checker(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("not RUNNING (status says STOPPED)", out)
        self.assertNotIn(" step ", out)
        rc, out = run_checker(Path(self.tmp.name) / "missing")
        self.assertEqual(rc, 1)
        self.assertIn("upload the tank program", out)

    def test_a_core_that_does_not_scan_fails(self):
        with FakePlc(self.root, scanning=False):
            rc, out = run_checker(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("cycle counter did not move", out)

    def test_no_timing_figures_printed(self):
        with FakePlc(self.root):
            _, out = run_checker(self.root, lab=passing_lab())
        self.assertNotRegex(out, r"\d\s*(ms|µs|us|s)\b")


class CtlCommand(unittest.TestCase):
    CTL = REPO / "port" / "qnx" / "openplc-ctl.sh"

    def ctl(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "openplc-qnx.conf"
            conf.write_text(f"OPENPLC_PORT_DIR='{REPO}'\nOPENPLC_STATE_DIR='{tmp}'\nOPENPLC_LOG_FILE='{tmp}/log'\n")
            env = dict(os.environ, OPENPLC_QNX_CONF=str(conf))
            return subprocess.run(["sh", str(self.CTL), "check", *args], env=env, capture_output=True, text=True)

    def test_check_tank_reaches_the_lab_file(self):
        r = self.ctl("tank", "--devfs", "/nonexistent/openplc")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("# Tank lab:", r.stdout)
        self.assertIn("no /nonexistent/openplc", r.stdout)

    def test_no_bare_all_args_under_set_u(self):
        """The QSTI ksh stops with "@: parameter not set" on a bare "$@" when there are no arguments
        (seen on the target: `openplc-ctl check tank`); bash and dash on the host do not."""
        import re
        text = self.CTL.read_text()
        self.assertIn("set -eu", text)
        body = text[text.index("ctl_check() {"):]
        lines = body[:body.index("\n}\n")].splitlines() + [ln for ln in text.splitlines() if ln.strip().startswith("check)")]
        bare = [ln for ln in lines if re.search(r'(?<!\{1\+)"\$@"', ln) and not ln.lstrip().startswith("#")]
        self.assertEqual(bare, [], 'write ${1+"$@"}')

    def test_bad_names_refused(self):
        for args, msg in ((("../x",), "letters, digits"), ((), "usage"), (("nolab",), "no lab file")):
            r = self.ctl(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn(msg, r.stderr)


if __name__ == "__main__":
    unittest.main()
