# SPDX-License-Identifier: GPL-3.0-only
"""Tank advisor (ADR 0031): reads only, rule sentences EN/MS, optional model mode with fallback. No network."""
import ast
import contextlib
import io
import json
import os
import string
import sys
import tempfile
import unittest
import unittest.mock
import urllib.error
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ADV = REPO / "demo" / "advisor"
sys.path.insert(0, str(ADV))
import advisor  # noqa: E402

LIM = {"low": 300, "high": 800, "alarm": 950}
ST = "VAR\n    LOW_LEVEL : INT := 300; (* x *)\n    HIGH_LEVEL : INT := 800;\n    ALARM_LEVEL : INT := 950;\nEND_VAR\n"


def snap(level=500, pump=0, alarm=0, stop=0, plc="RUNNING"):
    return {"plc": plc, "level": level, "pump": pump, "alarm": alarm, "stop_input": stop}


class FakeDevfs:
    """A directory shaped like /dev/openplc for the tank's files."""

    def __init__(self, tmp, values, status="plc=RUNNING\ncycles=7\n"):
        self.root = Path(tmp)
        tank = advisor.load_settings()["tank"]
        if status is not None:
            (self.root / "status").write_text(status)
        for name, value in values.items():
            p = self.root / tank["signals"][name]["devfs"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"{value}\n")
        self.dev = advisor.Device(tank, self.root)


class Settings(unittest.TestCase):
    def test_thresholds_come_from_the_plc_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp) / "p.st"
            st.write_text(ST)
            got = advisor.read_thresholds(st, {"low": "LOW_LEVEL", "high": "HIGH_LEVEL", "alarm": "ALARM_LEVEL"})
        self.assertEqual(got, LIM)

    def test_missing_constant_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp) / "p.st"
            st.write_text("VAR END_VAR")
            with self.assertRaises(ValueError):
                advisor.read_thresholds(st, {"low": "LOW_LEVEL"})

    def test_shipped_settings_load_and_thresholds_are_ordered(self):
        cfg = advisor.load_settings()
        lim = cfg["limits"]
        self.assertEqual(set(lim), {"low", "high", "alarm"})
        self.assertTrue(lim["low"] < lim["high"] < lim["alarm"])
        self.assertGreater(cfg["advisor"]["interval_s"], 0)

    def test_text_has_both_languages_with_the_same_keys_and_fields(self):
        text = advisor.load_text()
        cfg = advisor.load_settings()
        self.assertEqual(set(cfg["advisor"]["langs"]), {"en", "ms"})
        self.assertEqual(set(text["en"]), set(text["ms"]))
        for key in text["en"]:
            fields = lambda s: sorted(f for f in string.Formatter().parse(s) if f[1])  # noqa: E731
            self.assertEqual([f[1] for f in fields(text["en"][key])], [f[1] for f in fields(text["ms"][key])], key)

    def test_every_state_and_trend_has_a_sentence(self):
        text = advisor.load_text()
        keys = {"no_device", "plc_not_running", "no_values", "alarm", "stop_held", "anomaly_stop_pump",
                "anomaly_low_pump_off", "anomaly_high_pump_on", "filling", "draining",
                "trend_rising", "trend_falling", "trend_steady", "trend_unknown", "trend_switched"}
        for lang in ("en", "ms"):
            self.assertLessEqual(keys, set(text[lang]))


class Classify(unittest.TestCase):
    def test_states(self):
        c = lambda **kw: advisor.classify(snap(**kw), LIM)  # noqa: E731
        self.assertEqual(advisor.classify({"plc": None}, LIM), "no_device")
        self.assertEqual(c(plc="STOPPED"), "plc_not_running")
        self.assertEqual(c(level=None), "no_values")
        self.assertEqual(c(level=960, alarm=1), "alarm")
        self.assertEqual(c(stop=1), "stop_held")
        self.assertEqual(c(stop=1, pump=1), "anomaly_stop_pump")
        self.assertEqual(c(level=250, pump=0), "anomaly_low_pump_off")
        self.assertEqual(c(level=850, pump=1), "anomaly_high_pump_on")
        self.assertEqual(c(level=500, pump=1), "filling")
        self.assertEqual(c(level=500, pump=0), "draining")

    def test_trend(self):
        self.assertEqual(advisor.trend(None, 500, 5), "trend_unknown")
        self.assertEqual(advisor.trend(500, 503, 5), "trend_steady")
        self.assertEqual(advisor.trend(500, 520, 5), "trend_rising")
        self.assertEqual(advisor.trend(500, 480, 5), "trend_falling")

    def test_trend_agrees_with_the_pump(self):
        self.assertEqual(advisor.trend(500, 520, 5, pump=1, prev_pump=1), "trend_rising")
        self.assertEqual(advisor.trend(520, 500, 5, pump=0, prev_pump=0), "trend_falling")
        self.assertEqual(advisor.trend(493, 779, 5, pump=0, prev_pump=1), "trend_switched")  # switched between looks
        self.assertEqual(advisor.trend(493, 779, 5, pump=0), "trend_switched")  # rising with the pump off
        self.assertEqual(advisor.trend(700, 400, 5, pump=1), "trend_switched")  # falling with the pump on
        self.assertEqual(advisor.trend(500, 503, 5, pump=1, prev_pump=0), "trend_switched")

    def test_draining_is_never_said_rising(self):
        """Seen in a take: look 493 with the pump on, then 779 with it off, read 'draining ... rising'."""
        cfg, text, lines = advisor.load_settings(), advisor.load_text(), []
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 779, "stop_input": 0, "pump": 0, "alarm": 0})
            prev = {"plc": "RUNNING", "level": 493, "pump": 1, "alarm": 0, "stop_input": 0}
            got = advisor.look(2, f.dev, cfg, text, "rule", None, prev, lines.append)
        self.assertEqual(got["level"], 779)
        rules = [ln for ln in lines if ln.startswith("rule ")]
        self.assertEqual(len(rules), 2)
        for lang, line in zip(("en", "ms"), rules):
            self.assertNotIn(text[lang]["trend_rising"], line.split(":", 1)[1].split(";")[0].split(",")[-1])
            self.assertIn(text[lang]["trend_switched"], line)

    def test_rule_text_fills_values(self):
        text = advisor.load_text()
        s = advisor.rule_text("filling", snap(level=612, pump=1), LIM, "trend_rising", text["en"])
        self.assertIn("612", s)
        self.assertIn(str(LIM["high"]), s)
        self.assertIn(text["en"]["trend_rising"], s)


class ReadOnly(unittest.TestCase):
    def test_snapshot_reads_status_and_signals(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 640, "stop_input": 0, "pump": 1, "alarm": 0})
            self.assertEqual(f.dev.snapshot(), snap(level=640, pump=1))

    def test_no_status_file_means_no_device(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {}, status=None)
            self.assertEqual(f.dev.snapshot(), {"plc": None})

    def test_probe_write_reports_refused_and_allowed_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 1, "stop_input": 0, "pump": 1, "alarm": 0})
            pump = f.dev.path("pump")
            pump.chmod(0o444)
            res = dict(advisor.probe_write(f.dev))
            stop_mtime = f.dev.path("stop_input").stat().st_mtime_ns
            if os.geteuid() != 0:  # root ignores mode bits on a normal file system
                self.assertEqual(res[f.dev.files["pump"]], "refused (EACCES)")
            self.assertEqual(res[f.dev.files["stop_input"]], "ALLOWED")
            self.assertEqual(pump.read_text(), "1\n")
            self.assertEqual(f.dev.path("stop_input").read_text(), "0\n")
            self.assertEqual(f.dev.path("stop_input").stat().st_mtime_ns, stop_mtime)

    def test_main_probe_exit_code_is_2_when_a_write_open_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 1, "stop_input": 0, "pump": 1, "alarm": 0})
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = advisor.main(["--root", str(f.root), "--probe-write"])
        self.assertEqual(rc, 2)
        self.assertIn("ALLOWED", out.getvalue())

    def test_source_opens_files_only_for_reading(self):
        """Write-mode opens in advisor.py live only in probe_write (the deliberate EACCES try) and publish
        (the state file, outside the devfs root); everything else reads."""
        tree = ast.parse((ADV / "advisor.py").read_text())
        writes = {}
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for node in ast.walk(fn):
                hit = None
                if isinstance(node, ast.Attribute) and node.attr in (
                        "write_text", "write_bytes", "O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"):
                    hit = node.attr
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "open" and len(node.args) > 1:
                    mode = node.args[1]
                    if not (isinstance(mode, ast.Constant) and mode.value in ("r", "rb")):
                        hit = "open mode"
                if hit:
                    writes.setdefault(fn.name, set()).add(hit)
        self.assertEqual(writes, {"probe_write": {"O_WRONLY"}, "publish": {"O_WRONLY", "O_CREAT"}})

    def test_running_advisor_never_opens_a_tank_file_for_writing(self):
        """Record every open while main() takes looks in both modes: nothing under the devfs root is opened
        for writing; the one write is the state file."""
        import builtins
        seen = []
        real_os_open, real_io_open = os.open, io.open

        def rec_os_open(path, flags, *a, **k):
            seen.append((str(path), bool(flags & (os.O_WRONLY | os.O_RDWR))))
            return real_os_open(path, flags, *a, **k)

        def rec_io_open(file, mode="r", *a, **k):
            seen.append((str(file), any(c in str(mode) for c in "wax+")))
            return real_io_open(file, mode, *a, **k)

        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out_dir:
            f = FakeDevfs(tmp, {"level": 250, "stop_input": 0, "pump": 0, "alarm": 0})
            state = Path(out_dir, "advisor.json")
            env = {"LLM_URL": "https://llm.example.com/v1", "LLM_MODEL": "m", "LLM_KEY": "k"}
            with unittest.mock.patch.object(os, "open", rec_os_open), \
                    unittest.mock.patch.object(io, "open", rec_io_open), \
                    unittest.mock.patch.object(builtins, "open", rec_io_open), \
                    unittest.mock.patch.object(advisor.time, "sleep", lambda s: None), \
                    unittest.mock.patch.object(advisor, "ask_model", lambda *a: "ok"), \
                    unittest.mock.patch.dict(os.environ, env), \
                    contextlib.redirect_stdout(io.StringIO()):
                for mode in ("rule", "model"):
                    self.assertEqual(advisor.main(["--root", tmp, "--mode", mode, "--count", "2",
                                                   "--state-file", str(state)]), 0)
            rec = json.loads(state.read_text())
            root = str(Path(tmp).resolve())
            tank_reads = [p for p, w in seen if str(Path(p).resolve()).startswith(root)]
            tank_writes = [p for p, w in seen if w and str(Path(p).resolve()).startswith(root)]
        self.assertGreaterEqual(len(tank_reads), 2 * 2 * 5)  # status + 4 signals, 2 looks, 2 modes
        self.assertEqual(tank_writes, [])
        self.assertTrue(any(w and p.startswith(out_dir) for p, w in seen))
        self.assertEqual(rec["key"], "anomaly_low_pump_off")
        self.assertEqual(rec["source"], {"en": "model", "ms": "model"})
        self.assertEqual(set(rec["text"]), {"en", "ms"})

    def test_state_file_inside_the_devfs_root_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 500, "stop_input": 0, "pump": 0, "alarm": 0})
            for inside in (tmp, str(Path(tmp, "qx", "0.0")), str(Path(tmp, "x.json"))):
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(advisor.main(["--root", str(f.root), "--state-file", inside]), 2)
                self.assertIn("only reads", err.getvalue())
            self.assertFalse(Path(tmp, "x.json").exists())
        self.assertIsNone(advisor.state_path("", "/dev/openplc"))
        self.assertEqual(advisor.state_path("/tmp/a.json", "/dev/openplc"), Path("/tmp/a.json"))

    def test_publish_replaces_the_file_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "a.json")
            target.write_text("old")
            Path(tmp, f".a.json.{os.getpid()}").write_text("left over")
            advisor.publish(target, {"key": "filling", "text": {"en": "x"}})
            self.assertEqual(json.loads(target.read_text())["key"], "filling")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.json"])

    def test_look_record_names_rule_source_and_rule_text(self):
        got = []
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 500, "stop_input": 0, "pump": 1, "alarm": 0})
            cfg, text = advisor.load_settings(), advisor.load_text()
            advisor.look(1, f.dev, cfg, text, "rule", None, None, lambda s: None, record=got.append)
        self.assertEqual(got[0]["key"], "filling")
        self.assertEqual(got[0]["source"], {"en": "rule", "ms": "rule"})
        self.assertTrue(got[0]["text"]["ms"].startswith("Biasa"))


class Model(unittest.TestCase):
    def setUp(self):
        self.cfg = advisor.load_settings()
        self.text = advisor.load_text()
        self.mc = {"url": "https://llm.example.com/v1/chat/completions", "model": "m", "key": "SECRET-KEY-1"}

    def test_conf_needs_url_model_and_key_from_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(self.cfg, base=Path(tmp))
            (Path(tmp) / cfg["model"]["conf"]).write_text("url = https://x.example/v1\nmodel = m1\nkey = IGNORED\n")
            self.assertIsNone(advisor.model_conf(cfg, env={}))
            got = advisor.model_conf(cfg, env={"LLM_KEY": "k"})
            self.assertEqual(got, {"url": "https://x.example/v1", "model": "m1", "key": "k"})
            self.assertEqual(advisor.model_conf(cfg, env={"LLM_KEY": "k", "LLM_MODEL": "m2"})["model"], "m2")

    def test_request_shape_and_answer(self):
        seen = {}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            seen["body"] = json.loads(req.data)
            seen["auth"] = req.get_header("Authorization")
            seen["timeout"] = timeout
            return Resp(json.dumps({"choices": [{"message": {"content": " Pump on,\n filling. "}}]}).encode())

        got = advisor.ask_model(self.mc, self.cfg, self.text["en"], snap(), "rule", opener)
        self.assertEqual(got, "Pump on, filling.")
        self.assertEqual(seen["auth"], "Bearer SECRET-KEY-1")
        self.assertEqual(seen["timeout"], self.cfg["model"]["timeout_s"])
        self.assertEqual([m["role"] for m in seen["body"]["messages"]], ["system", "user"])
        self.assertEqual(seen["body"]["max_tokens"], self.cfg["model"]["max_tokens"])

    def test_empty_answer_is_named(self):
        def opener(req, timeout):
            body = {"choices": [{"finish_reason": "length", "message": {"content": "  "}}]}

            class Resp(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False
            return Resp(json.dumps(body).encode())

        with self.assertRaises(advisor.EmptyAnswer):
            advisor.ask_model(self.mc, self.cfg, self.text["en"], snap(), "rule", opener)
        self.assertEqual(advisor.why(advisor.EmptyAnswer("x")), "EmptyAnswer")

    def test_failure_falls_back_to_rule_and_never_prints_key_or_url(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(self.mc["url"], 401, "no " + self.mc["key"], {}, None)

        lines = []
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 500, "stop_input": 0, "pump": 1, "alarm": 0})
            advisor.look(1, f.dev, self.cfg, self.text, "model", self.mc, None, lines.append, opener)
        out = "\n".join(lines)
        self.assertIn("model en: no answer (HTTPError 401); the rule sentence stands", out)
        self.assertIn("model ms: no answer (HTTPError 401)", out)
        self.assertIn("rule en: ", out)
        self.assertNotIn(self.mc["key"], out)
        self.assertNotIn("llm.example.com", out)

    def test_rule_mode_never_calls_the_model(self):
        def opener(req, timeout):
            raise AssertionError("model called in rule mode")

        lines = []
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 500, "stop_input": 0, "pump": 0, "alarm": 0})
            advisor.look(1, f.dev, self.cfg, self.text, "rule", None, None, lines.append, opener)
        self.assertEqual([ln.split(":")[0] for ln in lines], ["look 1", "rule en", "rule ms"])
        self.assertTrue(lines[0].endswith("-> draining"))

    def test_main_rule_mode_without_settings_needs_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = FakeDevfs(tmp, {"level": 500, "stop_input": 0, "pump": 1, "alarm": 0})
            env = {k: os.environ.pop(k) for k in ("LLM_URL", "LLM_MODEL", "LLM_KEY") if k in os.environ}
            try:
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = advisor.main(["--root", str(f.root), "--count", "1", "--state-file", ""])
            finally:
                os.environ.update(env)
        self.assertEqual(rc, 0)
        self.assertIn("mode: rule", out.getvalue())
        self.assertIn("-> filling", out.getvalue())


class Repo(unittest.TestCase):
    def test_no_real_model_settings_are_tracked(self):
        example = (ADV / "advisor.conf.example").read_text()
        self.assertIn("llm.example.com", example)
        self.assertIn("/demo/advisor/advisor.conf", (REPO / ".gitignore").read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
