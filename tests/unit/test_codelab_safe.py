# SPDX-License-Identifier: GPL-3.0-only
"""The safe-state resource manager codelab: page, source file, translation and the step checker."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EN = REPO / "codelab" / "en" / "resmgr-safe-state.md"
MS = REPO / "codelab" / "ms" / "resmgr-safe-state.md"
SRC = REPO / "codelab" / "src" / "safe-state" / "safeout.c"
EXPECT = REPO / "codelab" / "en" / "resmgr-safe-state.expect.json"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ch = load("codelab_html_for_safe", "codelab-html.py")
ca = load("codelab_arahan_for_safe", "codelab-arahan.py")
ce = load("codelab_expect", "codelab-expect.py")


def code_blocks(path, lang=None):
    _meta, _title, steps = ch.parse(path.read_text())
    return [value for step in steps for kind, value in step["blocks"]
            if kind == "code" and (lang is None or value[0] == lang)]


class Page(unittest.TestCase):
    def test_c_blocks_are_the_source_file(self):
        blocks = [body for _lang, body in code_blocks(EN, "c")]
        self.assertGreaterEqual(len(blocks), 5)
        self.assertEqual("\n\n".join(blocks) + "\n", SRC.read_text())

    def test_one_hour_and_every_shell_block_marked(self):
        page = ca.parse(EN.read_text(), "en")
        self.assertEqual(page.errors + ca.limits(page, (10, 12), (55, 60)), [])

    def test_expected_steps_run_on_the_target(self):
        page = ca.parse(EN.read_text(), "en")
        run = {b.step for b in page.blocks if b.kind != "skip"}
        expect = json.loads(EXPECT.read_text())["steps"]
        self.assertEqual({int(k) for k in expect}, run)
        for patterns in expect.values():
            for p in patterns:
                re.compile(p)

    def test_no_timing_claims(self):
        # The QNX licence forbids publishing timings; the page states settings, never measurements.
        self.assertIsNone(re.search(r"\d\s*(ms|µs|us)\b|latency|jitter", EN.read_text()))


class MalayPage(unittest.TestCase):
    def test_same_code_and_steps(self):
        self.assertEqual(code_blocks(MS), code_blocks(EN))
        _m, _t, en = ch.parse(EN.read_text())
        _m, _t, ms = ch.parse(MS.read_text())
        self.assertEqual([s["seconds"] for s in ms], [s["seconds"] for s in en])

    def test_both_pages_are_in_the_site(self):
        site = json.loads((REPO / "codelab" / "site" / "site.json").read_text())
        sources = {p["source"] for p in site["pages"]}
        self.assertIn("codelab/en/resmgr-safe-state.md", sources)
        self.assertIn("codelab/ms/resmgr-safe-state.md", sources)


class StepChecker(unittest.TestCase):
    OUT = "\n".join([
        "== step 4: Read (line 10)", "safeout: /dev/safeout ready", "0", "1",
        "sh: line 6: echo: write error: Invalid argument", "7 refused",
        "== step 5: Owner (line 20)", "x",
    ])

    def test_split(self):
        steps = ce.split_steps("noise\n" + self.OUT)
        self.assertEqual(sorted(steps), [4, 5])
        self.assertEqual(steps[5], ["x"])
        titles = {}
        ce.split_steps(self.OUT, titles)
        self.assertEqual(titles, {4: "Read", 5: "Owner"})

    def test_in_order_pass(self):
        report, ok = ce.check({"steps": {"4": ["ready$", "^0$", "^1$", "Invalid argument$", "^7 refused$"]}}, self.OUT)
        self.assertTrue(ok)
        self.assertEqual(report, ["PASS step 4 (Read): 5 expected lines"])

    def test_out_of_order_and_missing_fail(self):
        report, ok = ce.check({"steps": {"4": ["^1$", "^0$"], "6": ["x"]}}, self.OUT)
        self.assertFalse(ok)
        self.assertEqual(report, ["FAIL step 4 (Read): nothing matches '^0$'", "FAIL step 6: no output"])


if __name__ == "__main__":
    unittest.main()
