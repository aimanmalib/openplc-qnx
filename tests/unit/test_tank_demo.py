# SPDX-License-Identifier: GPL-3.0-only
"""Tank demo: plant physics, settings, page text, both I/O paths and the web API (stdlib only)."""
import argparse
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TANK = REPO / "demo" / "tank"
sys.path.insert(0, str(TANK))
import modbus  # noqa: E402
import plant  # noqa: E402
import tankio  # noqa: E402
import web  # noqa: E402

CFG = {"tick_ms": 100, "start_level": 500, "max_level": 1000, "outflow_per_s": 40, "pump_inflow_per_s": 110}


class PlantStep(unittest.TestCase):
    def test_drains_without_pump_and_fills_with_it(self):
        self.assertEqual(plant.step(500, False, 1.0, CFG), 460)
        self.assertEqual(plant.step(500, True, 1.0, CFG), 570)

    def test_clamped_to_tank(self):
        self.assertEqual(plant.step(10, False, 1.0, CFG), 0)
        self.assertEqual(plant.step(990, True, 1.0, CFG), 1000)

    def test_run_reads_pump_and_writes_level(self):
        class Fake:
            levels = []

            def write_level(self, v):
                self.levels.append(v)

            def read_outputs(self):
                return {"pump": True, "alarm": False}

        clock = iter(i * 0.5 for i in range(10))
        fake = Fake()
        plant.run(fake, CFG, ticks=2, clock=lambda: next(clock), sleep=lambda _s: None)
        self.assertEqual(fake.levels, [500, 535, 570])


class Settings(unittest.TestCase):
    def test_tank_toml_has_every_section_the_code_reads(self):
        s = tankio.load_settings()
        for section in ("plant", "modbus", "devfs", "signals", "web", "advisor", "hmi", "hmi3d"):
            self.assertIn(section, s)
        self.assertEqual(set(s["plant"]), set(CFG))
        self.assertEqual(set(s["signals"]), {"level", "stop_input", "pump", "alarm"})

    def test_signals_match_program_addresses(self):
        s = tankio.load_settings()["signals"]
        io = json.loads((TANK / "program.json").read_text())["io"]
        self.assertEqual(io["level"]["address"], f"%IW{s['level']['register']}")
        self.assertEqual(io["stop_input"]["address"], f"%IX0.{s['stop_input']['bit']}")
        self.assertEqual(io["pump"]["address"], f"%QX0.{s['pump']['coil']}")
        self.assertEqual(io["alarm"]["address"], f"%QX0.{s['alarm']['coil']}")

    def test_overrides(self):
        args = argparse.Namespace(port=9001, runtime_url="https://h:1", plant="10.0.0.2:15020", runtime=None)
        s = web.apply_overrides(tankio.load_settings(), args)
        self.assertEqual((s["web"]["port"], s["modbus"]["plant_host"], s["modbus"]["plant_port"]), (9001, "10.0.0.2", 15020))


class PageText(unittest.TestCase):
    def test_en_and_ms_have_the_same_keys_and_no_empty_text(self):
        teks = json.loads((TANK / "teks.json").read_text())
        self.assertEqual(set(teks["en"]), set(teks["ms"]))
        for lang in ("en", "ms"):
            self.assertTrue(all(isinstance(v, str) and v.strip() for v in teks[lang].values()), lang)

    def test_page_uses_only_known_keys_and_is_self_contained(self):
        import re
        html = (TANK / "page.html").read_text()
        keys = set(json.loads((TANK / "teks.json").read_text())["en"])
        used = set(re.findall(r'data-t(?:-label)?="(\w+)"', html)) | set(re.findall(r'\bt\("(\w+)"', html))
        self.assertTrue(used, "no text keys found")
        self.assertLessEqual(used - {"mark_"}, keys)
        self.assertNotRegex(html, r'(src|href)="(https?:)?//')

    def test_render_fills_text_and_marks(self):
        page = web.render_page(tankio.load_settings())
        self.assertNotIn("/*TEKS*/", page)
        self.assertIn('"low": 300', page)
        self.assertIn("Educational prototype, not for controlling real machinery.", page)

    def test_no_safety_wording(self):
        text = ((TANK / "teks.json").read_text() + (TANK / "page.html").read_text()).lower()
        for word in ("e-stop", "emergency", "safety", "kecemasan"):
            self.assertNotIn(word, text)


class IsaPage(unittest.TestCase):
    """Alarm list, level trend and watchdog row (ADR 0042): what they show comes from tank.toml [hmi]."""

    def setUp(self):
        import re
        self.re = re
        self.hmi = tankio.load_settings()["hmi"]
        self.html = (TANK / "page.html").read_text()
        self.teks = json.loads((TANK / "teks.json").read_text())

    def test_every_configured_alarm_is_a_known_condition_with_text(self):
        body = self.html.split("const ALARM_TEST = {", 1)[1].split("};", 1)[0]
        known = set(self.re.findall(r"^\s+(\w+): \(s\) =>", body, self.re.M))
        self.assertEqual(known, {"level_high", "watchdog_trip", "plc_not_running"})
        keys = [a["key"] for a in self.hmi["alarms"]]
        self.assertTrue(keys)
        self.assertEqual(len(keys), len(set(keys)))
        for a in self.hmi["alarms"]:
            self.assertIn(a["key"], known)
            self.assertIn(a["priority"], ("high", "medium"))
            self.assertIn(f'{a["priority"]}: "M', self.html, "priority without a shape")
            for lang in ("en", "ms"):
                self.assertIn(f'alarm_{a["key"]}', self.teks[lang])
                self.assertIn(f'priority_{a["priority"]}', self.teks[lang])

    def test_alarm_states_and_watchdog_words_have_text(self):
        for lang in ("en", "ms"):
            for key in ("alarm_state_unack", "alarm_state_ack", "alarm_state_cleared", "wd_armed", "wd_waiting",
                        "wd_idle", "wd_tripped", "wd_none"):
                self.assertIn(key, self.teks[lang])
            self.assertIn("{mark}", self.teks[lang]["alarm_level_high"])
            self.assertIn("{s}", self.teks[lang]["trend_heading"])

    def test_page_gets_the_trend_span_and_alarms_from_config(self):
        settings = tankio.load_settings()
        settings["hmi"]["trend_s"] = 97
        settings["hmi"]["alarms"] = [{"key": "level_high", "priority": "medium"}]
        cfg = web.page_config(settings)
        self.assertEqual(cfg["trend_s"], 97)
        self.assertEqual(cfg["alarms"], [{"key": "level_high", "priority": "medium"}])
        self.assertIn('"trend_s": 97', web.render_page(settings))
        self.assertGreater(self.hmi["trend_s"], 0)

    def test_no_numbers_for_the_marks_in_the_page(self):
        # trend and vessel marks are drawn from CONFIG.marks (program.json); the page holds no level values
        for value in ("300", "800", "950"):
            self.assertNotIn(value, self.html.split("<script>", 1)[1])


class AdvisorPanel(unittest.TestCase):
    """The page shows the latest look of demo/advisor/advisor.py from its state file (ADR 0031)."""

    def conf(self, tmp):
        return {"state_file": str(Path(tmp, "advisor.json")), "stale_s": 20}

    def write(self, tmp, **rec):
        base = {"at": 1000.0, "key": "filling", "mode": "rule", "text": {"en": "Normal.", "ms": "Biasa."},
                "source": {"en": "rule", "ms": "rule"}}
        base.update(rec)
        Path(tmp, "advisor.json").write_text(json.dumps(base))

    def test_fresh_look_is_shown(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, source={"en": "model", "ms": "rule"})
            got = web.advisor_state(self.conf(tmp), now=1005.0)
        self.assertEqual(got, {"key": "filling", "age_s": 5, "text": {"en": "Normal.", "ms": "Biasa."},
                               "source": {"en": "model", "ms": "rule"}})

    def test_age_is_whole_seconds_and_the_page_shows_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp)
            self.assertEqual(web.advisor_state(self.conf(tmp), now=1003.6)["age_s"], 4)
            self.assertEqual(web.advisor_state(self.conf(tmp), now=999.5)["age_s"], 0)  # clock skew reads as now
        page = (REPO / "demo" / "tank" / "page.html").read_text()
        self.assertIn('t("advisor_age", { age: a.age_s })', page)
        teks = json.loads((REPO / "demo" / "tank" / "teks.json").read_text())
        for lang in ("en", "ms"):
            self.assertIn("{age}", teks[lang]["advisor_age"])

    def test_missing_stale_or_broken_file_reads_as_no_advisor(self):
        with tempfile.TemporaryDirectory() as tmp:
            conf = self.conf(tmp)
            self.assertIsNone(web.advisor_state(conf, now=1000.0))  # no file
            self.write(tmp)
            self.assertIsNone(web.advisor_state(conf, now=1000.0 + 21))  # older than stale_s
            for bad in ("{", "[]", '{"at": "x", "key": "a", "text": {}}', '{"at": 1000, "key": "a", "text": "x"}'):
                Path(tmp, "advisor.json").write_text(bad)
                self.assertIsNone(web.advisor_state(conf, now=1000.0), bad)
        self.assertIsNone(web.advisor_state({"state_file": "", "stale_s": 20}))

    def test_long_answer_is_cut_and_unknown_source_reads_as_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, text={"en": "x" * 5000}, source={"en": "<b>"})
            got = web.advisor_state(self.conf(tmp), now=1000.0)
        self.assertEqual(len(got["text"]["en"]), web.ADVISOR_TEXT_MAX)
        self.assertEqual(got["source"], {"en": "rule"})

    def test_api_carries_the_advisor(self):
        class Io:
            read_level = read_stop = runtime_status = lambda self: None
            read_outputs = lambda self: None  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp:
            self.write(tmp, at=__import__("time").time())
            self.assertEqual(web.tank_state(Io(), None, self.conf(tmp))["advisor"]["key"], "filling")
        self.assertIsNone(web.tank_state(Io(), None)["advisor"])

    def test_tone_keys_are_real_advisor_messages(self):
        adv = tankio.load_settings()["advisor"]
        keys = set(json.loads((REPO / "demo" / "advisor" / "teks.json").read_text())["en"])
        self.assertTrue(adv["check_keys"] and adv["alarm_keys"])
        self.assertLessEqual(set(adv["check_keys"]) | set(adv["alarm_keys"]), keys)
        self.assertFalse(set(adv["check_keys"]) & set(adv["alarm_keys"]))
        page = web.render_page(tankio.load_settings())
        self.assertIn('"check": ["anomaly_stop_pump"', page)

    def test_state_file_is_outside_the_devfs_root(self):
        s = tankio.load_settings()
        root, sf = Path(s["devfs"]["root"]), Path(s["advisor"]["state_file"])
        self.assertNotIn(root, sf.parents)


class RuntimeImage(modbus.PlantImage):
    """Stands in for the runtime's Modbus server: outputs as coils (function code 1)."""

    def handle(self, pdu):
        if pdu[0] == 1:
            return bytes([1]) + super().handle(bytes([2]) + pdu[1:])[1:]
        return super().handle(pdu)


class Servers(unittest.TestCase):
    """A plant server and a fake runtime Modbus server on loopback; ModbusIo as plant.py and web.py use it."""

    def setUp(self):
        self.image = modbus.PlantImage()
        self.plant = modbus.make_server("127.0.0.1", 0, self.image)
        self.outputs = RuntimeImage()
        self.runtime = modbus.make_server("127.0.0.1", 0, self.outputs)
        for srv in (self.plant, self.runtime):
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.settings = tankio.load_settings()
        m = self.settings["modbus"]
        m["plant_host"], m["plant_port"] = "127.0.0.1", self.plant.server_address[1]
        m["runtime_host"], m["runtime_port"] = "127.0.0.1", self.runtime.server_address[1]

    def tearDown(self):
        for srv in (self.plant, self.runtime):
            srv.shutdown()
            srv.server_close()

    def test_plant_side_and_client_side_agree(self):
        inproc = tankio.ModbusIo(self.settings, image=self.image)
        client = tankio.ModbusIo(self.settings)
        inproc.write_level(640)
        self.assertEqual(client.read_level(), 640)
        self.assertTrue(client.set_stop(True))
        self.assertTrue(inproc.read_stop())
        self.outputs.bits[0] = True
        self.assertEqual(client.read_outputs(), {"pump": True, "alarm": False})
        client.close()

    def test_missing_runtime_reads_as_none(self):
        self.settings["modbus"]["runtime_port"] = 1
        self.assertIsNone(tankio.ModbusIo(self.settings).read_outputs())

    def test_web_api(self):
        io = tankio.ModbusIo(self.settings)
        io.write_level(812)
        srv = web.ThreadingHTTPServer(("127.0.0.1", 0), web.make_handler(io, "<html>page</html>"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/api/tank") as r:
                self.assertEqual(json.load(r), {"level": 812, "stop": False, "pump": False, "alarm": False, "runtime": None,
                                                  "advisor": None, "watchdog": None})
            req = urllib.request.Request(base + "/api/stop", data=b'{"on": true}', method="POST")
            with urllib.request.urlopen(req) as r:
                self.assertEqual(json.load(r), {"stop": True})
            self.assertTrue(self.image.bits[3])
            bad = urllib.request.Request(base + "/api/stop", data=b'{"on": "yes"}', method="POST")
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(bad)
            self.assertEqual(err.exception.code, 400)
            with urllib.request.urlopen(base + "/") as r:
                self.assertIn("text/html", r.headers["Content-Type"])
        finally:
            io.close()
            srv.shutdown()
            srv.server_close()


class Devfs(unittest.TestCase):
    def test_files_round_trip(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("iw", "ix", "qx"):
                Path(root, name).mkdir()
            Path(root, "qx", "0.0").write_text("1\n")
            Path(root, "qx", "0.1").write_text("0\n")
            Path(root, "status").write_text("plugin=running\nplc=RUNNING\ncycles=12\nversion=0.1.0\n")
            s = tankio.load_settings()
            s["devfs"]["root"] = root
            io = tankio.DevfsIo(s)
            io.write_level(333)
            self.assertEqual(io.read_level(), 333)
            self.assertTrue(io.set_stop(True))
            self.assertEqual(Path(root, "ix", "0.3").read_text(), "1\n")
            self.assertEqual(io.read_outputs(), {"pump": True, "alarm": False})
            self.assertEqual(web.tank_state(io, None)["runtime"], "RUNNING")

    def test_status_shows_only_the_plc_state(self):
        # the resmgr status file (plugins/qnx_resmgr) has key=value lines; the page shows the plc word only,
        # never the scan counter (no timing or count figures in public material, PRD K0 M1)
        with tempfile.TemporaryDirectory() as root:
            Path(root, "status").write_text("plugin=running\nplc=STOPPED\ncycles=3681\nix_bytes=8\n")
            s = tankio.load_settings()
            s["devfs"]["root"] = root
            self.assertEqual(tankio.DevfsIo(s).runtime_status(), "STOPPED")
            Path(root, "status").write_text("plugin=running\n")
            self.assertIsNone(tankio.DevfsIo(s).runtime_status())

    def test_missing_device_reads_as_none(self):
        s = tankio.load_settings()
        s["devfs"]["root"] = "/nonexistent/openplc"
        io = tankio.DevfsIo(s)
        self.assertEqual((io.read_level(), io.read_stop(), io.read_outputs()), (None, None, None))


if __name__ == "__main__":
    unittest.main()
