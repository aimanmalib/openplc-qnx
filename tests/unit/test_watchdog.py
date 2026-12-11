# SPDX-License-Identifier: GPL-3.0-only
"""Heartbeat watchdog openplc-wd (ADR 0040), host side: the counting logic in C, the settings that
must agree across files, the slm configuration, and how the tank plant holds its outputs safe."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PORT = REPO / "port" / "qnx"
WD = PORT / "watchdog"
TANK = REPO / "demo" / "tank"
sys.path.insert(0, str(TANK))
import plant  # noqa: E402
import tankio  # noqa: E402
import web  # noqa: E402

from tests.unit.test_port_skeleton import env, read_conf  # noqa: E402


class LogicTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "no C compiler on this host")
    def test_counting_logic(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "wd-logic"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{WD}", "-o", str(exe),
                            str(REPO / "tests" / "host" / "wd-logic.c"), str(WD / "wd_logic.c")],
                           check=True, capture_output=True, text=True)
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("FAIL", r.stdout)
        self.assertGreaterEqual(r.stdout.count("PASS"), 15)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.conf = read_conf(PORT / "openplc-qnx.conf")
        self.tank = tankio.load_settings()

    def test_keys(self):
        for key in ("OPENPLC_WATCHDOG", "OPENPLC_WD_NAME", "OPENPLC_WD_TICK_MS", "OPENPLC_WD_MISSES",
                    "OPENPLC_WD_PRIORITY", "OPENPLC_WD_KILL", "OPENPLC_WD_STATE_DIR", "OPENPLC_WD_ABILITIES"):
            self.assertTrue(self.conf.get(key), key)
        self.assertIn("pathspace", self.conf["OPENPLC_WD_ABILITIES"].split())

    def test_plugin_finds_the_watchdog_by_the_same_name(self):
        plugin = json.loads((REPO / "plugins" / "qnx_resmgr" / "qnx_resmgr.json").read_text())
        self.assertEqual(plugin["watchdog"], self.conf["OPENPLC_WD_NAME"])

    def test_plant_reads_the_file_the_watchdog_writes(self):
        self.assertEqual(self.tank["watchdog"]["state_file"], self.conf["OPENPLC_WD_STATE_DIR"] + "/state.json")

    def test_safe_pump_is_off(self):
        self.assertIs(self.tank["watchdog"]["safe_outputs"]["pump"], False)


class SupervisorTest(unittest.TestCase):
    def run_xml(self, watchdog):
        with tempfile.TemporaryDirectory() as tmp:
            conf = (PORT / "openplc-qnx.conf").read_text().replace(
                "OPENPLC_WATCHDOG=yes", f"OPENPLC_WATCHDOG={watchdog}")
            path = Path(tmp) / "test.conf"
            path.write_text(conf)
            return subprocess.run(["sh", str(PORT / "install-qnx.sh"), "--slm-xml"],
                                  env=env(OPENPLC_QNX_CONF=str(path)), capture_output=True, text=True, timeout=60)

    def test_slm_watches_the_watchdog_too(self):
        r = self.run_xml("yes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('<SLM:component name="openplc-wd">', r.stdout)
        self.assertIn("<SLM:args>watchdog</SLM:args>", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("</SLM:system>"))

    def test_watchdog_off_leaves_one_component(self):
        r = self.run_xml("no")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.count("<SLM:component "), 1)
        self.assertTrue(r.stdout.rstrip().endswith("</SLM:system>"))

    def test_target_scripts_leave_the_watchdog_running(self):
        # qnx-nonroot.sh ends every process of the service user (openplc-wd too); "start" brought back
        # the server only and left the watchdog off for the next run (found by the tank shots, ADR 0042)
        for name in ("qnx-nonroot.sh", "qnx-tank-shots.sh"):
            text = (REPO / "scripts" / name).read_text()
            self.assertIn("openplc-ctl reload", text, name)
            self.assertNotRegex(text, r"openplc-ctl (start|restart)\b", name)

    def test_ctl_knows_watchdog_and_reload(self):
        text = (PORT / "openplc-ctl.sh").read_text()
        self.assertIn("watchdog) ctl_watchdog ;;", text)
        self.assertIn("reload) ctl_reload ;;", text)


class PlantTest(unittest.TestCase):
    class Io:
        reads = 0

        def read_outputs(self):
            PlantTest.Io.reads += 1
            return {"pump": True, "alarm": False}

        read_level = read_stop = lambda self: 0  # noqa: E731
        write_level = lambda self, v: None  # noqa: E731

    def settings(self, tmp, record):
        s = tankio.load_settings()
        path = Path(tmp) / "state.json"
        if record is not None:
            path.write_text(record if isinstance(record, str) else json.dumps(record))
        s["watchdog"]["state_file"] = str(path)
        return s

    def test_tripped_watchdog_holds_the_pump_off_without_reading_the_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.settings(tmp, {"state": "tripped", "safe": True, "pid": 7, "trips": 1, "reason": "no-beat"})
            PlantTest.Io.reads = 0
            self.assertEqual(tankio.read_outputs(self.Io(), s), {"pump": False, "alarm": True})
            self.assertEqual(PlantTest.Io.reads, 0)

    def test_armed_missing_or_broken_file_reads_the_plc(self):
        for rec in ({"state": "armed", "safe": False}, None, "{not json", "[1]"):
            with self.subTest(rec=rec), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(tankio.read_outputs(self.Io(), self.settings(tmp, rec)), {"pump": True, "alarm": False})

    def test_no_watchdog_section(self):
        s = tankio.load_settings()
        del s["watchdog"]
        self.assertIsNone(tankio.watchdog_state(s))
        self.assertEqual(tankio.read_outputs(self.Io(), s), {"pump": True, "alarm": False})

    def test_plant_drains_while_tripped(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.settings(tmp, {"state": "tripped", "safe": True})
            cfg = dict(s["plant"], start_level=500)
            t = iter(range(100))
            level = plant.run(self.Io(), cfg, ticks=5, clock=lambda: next(t), sleep=lambda _: None,
                              outputs=lambda: tankio.read_outputs(self.Io(), s))
        self.assertLess(level, 500)

    def test_page_state_shows_the_watchdog(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = self.settings(tmp, {"state": "tripped", "safe": True, "trips": 2})
            got = web.tank_state(self.Io(), None, None, s)
        self.assertEqual(got["watchdog"], {"state": "tripped", "safe": True, "trips": 2})
        self.assertIs(got["pump"], False)
        self.assertIsNone(web.tank_state(self.Io(), None)["watchdog"])


class SourceTest(unittest.TestCase):
    def test_watchdog_prints_no_times(self):
        """QDL 4.6(i): the watchdog's own output never carries a time or a rate."""
        src = (WD / "openplc-wd.c").read_text()
        for line in src.splitlines():
            if "fprintf" in line and "usage:" not in line:
                self.assertNotRegex(line, r"tick_ms|tv_nsec|\bms\b|µs|usec", line)


if __name__ == "__main__":
    unittest.main()
