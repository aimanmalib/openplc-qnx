# SPDX-License-Identifier: GPL-3.0-only
"""Compatibility matrix: scripts/compat-project.py (third-party ST -> Editor v4 project),
scripts/compat.py (reasons, outcomes, report) and the pinned list tests/compat/programs.json."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), REPO / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wrap = load("compat-project")
compat = load("compat")

V3 = """FUNCTION_BLOCK scale
  VAR_INPUT
    raw : UINT;
  END_VAR
  VAR_OUTPUT
    out : REAL;
  END_VAR
  out := UINT_TO_REAL(raw) / 65535.0;
END_FUNCTION_BLOCK

PROGRAM main
  VAR
    level AT %IW3 : UINT;
    start AT %IX1.2 : BOOL;
    pump AT %QX2.1 : BOOL;
    setpoint AT %MW7 : UINT;
    sc : scale;
  END_VAR
  VAR_EXTERNAL
    run_bit : BOOL;
  END_VAR
  sc(raw := level);
  pump := start AND run_bit;
END_PROGRAM

CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    VAR_GLOBAL
      run_bit AT %QX0.0 : BOOL := 1;
    END_VAR
    TASK MainTask(INTERVAL := T#200ms,PRIORITY := 0);
    PROGRAM instance0 WITH MainTask : main;
  END_RESOURCE
END_CONFIGURATION
"""

STRUCPP = """(* comment with PROGRAM inside: not a block *)
PROGRAM Blink
  VAR
    led : BOOL;
  END_VAR
  led := NOT led;
END_PROGRAM
"""


class Wrapper(unittest.TestCase):
    def test_v3_file_becomes_one_pou_per_file_and_project_config(self):
        project, pous = wrap.build(V3, "demo")
        self.assertEqual([(k, n) for k, n, _ in pous], [("FUNCTION_BLOCK", "scale"), ("PROGRAM", "main")])
        resource = project["data"]["configuration"]["resource"]
        self.assertEqual(resource["tasks"], [{"name": "MainTask", "triggering": "Cyclic", "interval": "T#200ms",
                                              "priority": 0}])
        self.assertEqual(resource["instances"], [{"name": "instance0", "program": "main", "task": "MainTask"}])
        self.assertEqual(resource["globalVariables"][0]["name"], "run_bit")
        self.assertEqual(resource["globalVariables"][0]["location"], "%QX0.0")
        self.assertEqual(resource["globalVariables"][0]["initialValue"], "1")

    def test_pou_text_is_copied_unchanged(self):
        _, pous = wrap.build(V3, "demo")
        for _, _, body in pous:
            self.assertIn(body.strip(), V3)

    def test_outputs_sized_on_the_server_inputs_on_a_remote_device(self):
        project, _ = wrap.build(V3, "demo")
        mapping = project["data"]["servers"][0]["modbusSlaveConfig"]["bufferMapping"]
        self.assertEqual(mapping["coils"]["qxBits"], 24)  # %QX2.1 -> bytes 0..2
        self.assertEqual(mapping["inputRegisters"]["iwCount"], 4)  # %IW3
        self.assertEqual(mapping["discreteInputs"]["ixBits"], 16)  # %IX1.2
        self.assertEqual(mapping["holdingRegisters"]["mwCount"], 8)  # %MW7
        groups = project["data"]["remoteDevices"][0]["modbusTcpConfig"]["ioGroups"]
        self.assertEqual({(g["functionCode"], g["offset"], g["ioPoints"][0]["iecLocation"]) for g in groups},
                         {("2", "10", "%IX1.2"), ("4", "3", "%IW3")})

    def test_file_without_configuration_gets_a_default_task(self):
        project, pous = wrap.build(STRUCPP, "blink")
        self.assertEqual([n for _, n, _ in pous], ["Blink"])
        resource = project["data"]["configuration"]["resource"]
        self.assertEqual(resource["tasks"][0]["interval"], wrap.DEFAULT_INTERVAL)
        self.assertEqual(resource["instances"][0]["program"], "Blink")
        self.assertEqual(project["data"]["servers"], [])
        self.assertEqual(project["data"]["remoteDevices"], [])

    def test_type_blocks_are_refused_with_a_reason(self):
        with self.assertRaisesRegex(wrap.Unsupported, "TYPE"):
            wrap.build("TYPE\n  t : INT;\nEND_TYPE\n" + STRUCPP, "x")

    def test_write_lays_out_the_editor_folders(self):
        project, pous = wrap.build(V3, "demo")
        with tempfile.TemporaryDirectory() as tmp:
            wrap.write(project, pous, tmp)
            root = Path(tmp)
            self.assertTrue((root / "pous/programs/main.st").exists())
            self.assertTrue((root / "pous/function-blocks/scale.st").exists())
            self.assertEqual(json.loads((root / "project.json").read_text())["meta"]["name"], "demo")
            self.assertTrue((root / "devices/configuration.json").exists())


class Report(unittest.TestCase):
    def test_reason_keeps_error_lines_without_timestamps(self):
        text = "[10-12-26 22:53:16]: Directories created.\n[10-12-26 22:53:17]: Compilation aborted: 6 located\n"
        self.assertEqual(compat.reason_from(text), "Compilation aborted: 6 located")

    def test_reason_skips_the_host_info_line(self):
        text = "[t]:       Processor - undefined\n[t]: a.st:5:5: error: Type 'BOOL' is not compatible\n"
        self.assertEqual(compat.reason_from(text), "a.st:5:5: error: Type 'BOOL' is not compatible")

    def test_outcome_names_the_first_failed_step(self):
        ok = [{"step": "upload", "ok": True, "detail": ""}, {"step": "compile on the runtime", "ok": False,
                                                              "detail": "status=FAILED"}]
        self.assertEqual(compat.outcome(ok, {}), ("fail (compile on the runtime)", "status=FAILED"))
        editor = [{"step": "Editor build", "ok": False, "detail": "no program.zip"}]
        self.assertEqual(compat.outcome(editor, {"reason": "Editor: x"}), ("fail (Editor)", "Editor: x"))
        self.assertEqual(compat.outcome([{"step": "a", "ok": True, "detail": ""}] * 2, {})[0], "pass")


class PinnedList(unittest.TestCase):
    def test_list_shape(self):
        rows = json.loads((REPO / "tests/compat/programs.json").read_text())["programs"]
        self.assertGreaterEqual(len(rows), 8)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for r in rows:
            self.assertRegex(r["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(r["sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(r["repo"], r"^[\w.-]+/[\w.-]+$")
            self.assertTrue(r["license"] and r["path"].lower().endswith(".st"))


class Results(unittest.TestCase):
    """results/qnx/compat.md agrees with the list and with its own count."""

    def test_table_matches_list_and_count(self):
        md = REPO / "results/qnx/compat.md"
        if not md.exists():
            self.skipTest("no compat run recorded yet")
        text = md.read_text()
        rows = [ln for ln in text.splitlines() if ln.startswith("| [")]
        listed = json.loads((REPO / "tests/compat/programs.json").read_text())["programs"]
        self.assertEqual(len(rows), len(listed))
        for p in listed:
            self.assertTrue(any(p["commit"][:12] in r and p["repo"] in r for r in rows), p["id"])
        passed = sum("| pass |" in r for r in rows)
        self.assertIn(f"**{passed} of {len(rows)} programs pass.**", text)
        log = (REPO / "results/qnx/compat.log").read_text()
        self.assertRegex(log.splitlines()[0], r"^# uname -a: QNX ")
        self.assertIn(f"compat: {passed} of {len(rows)} programs compiled and ran", log)


if __name__ == "__main__":
    unittest.main()
