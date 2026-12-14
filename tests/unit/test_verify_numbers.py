"""scripts/verify-numbers.py: quoted counts must match results/ (ADR 0061).

The fixture is a small frozen tree, so the test does not depend on the counts in
this repository's own results files; CI runs the script on the real tree.
"""
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify-numbers.py"


def load():
    spec = importlib.util.spec_from_file_location("verify_numbers", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RESULTS = {
    "results/qnx/T3.md": "- result: **21 of 21 steps passed**\n",
    "results/qnx/T1.md": "- Passed: 6\n- Failed: 0\n",
    "results/qnx/T2.md": "| **all** | 505 | 466 | 13 | 10 | 16 | 466/489 |\n",
    "results/linux/T2.md": "| **all** | 505 | 468 | 11 | 10 | 16 | 468/489 |\n",
    "results/qnx/serangan.md": "- **34 of 34 attacks refused.**\n",
    "results/qnx/watchdog.log": "result: 17 of 17 checks passed\n",
    "results/qnx/beban-trace.md": ("| INFO | before the hog: late scans: 0 of 1624 |\n"
                                   "| INFO | under the hog: late scans: 0 of 5398 |\n"),
    "results/qnx/compat.md": "**8 of 11 programs pass.**\n",
}

README = (
    "# Fixture\n"
    "T3 21 of 21, C++ 6 of 6, pytest 466 of 489 (Linux: 468 of the same 489).\n"
    "34 of 34 attacks refused. 17 of 17 checks. 0 of 5398 scans late. 8 of 11 programs.\n"
)

SURFACES = {
    "README.md": README,
    "docs/hantar/HANTAR.md": "pytest 466 of 489. Linux passes 468 of the same 489.\n",
    "deck/kandungan.json": json.dumps({"value": "466 of 489", "label": "Linux passes 468 of the same 489"}),
    "codelab/site/landing.json": "{}",
    "docs/index.html": ("<td>On QNX</td><td>466 of 489</td></tr><tr><td>The same suites on Linux</td>"
                        "<td>468 of 489</td><td>0 of 5,398</td>"),
}


class VerifyNumbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.conf = json.loads((ROOT / "scripts" / "verify-numbers.json").read_text())

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for rel, text in {**RESULTS, **SURFACES}.items():
            p = self.tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)

    def run_script(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = self.mod.main(["--root", str(self.tmp)])
        return rc, out.getvalue() + err.getvalue()

    def edit(self, rel, old, new):
        p = self.tmp / rel
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, 1))

    def test_fixture_matches(self):
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)
        self.assertIn("0 of 5398", out)  # the hog line, not the baseline before it

    def test_readme_465_fails(self):
        self.edit("README.md", "466 of 489", "465 of 489")
        rc, out = self.run_script()
        self.assertEqual(rc, 1)
        self.assertIn("README.md:2: '465 of 489'", out)

    def test_linux_count_is_checked_against_the_linux_log(self):
        self.edit("docs/hantar/HANTAR.md", "468 of the same", "466 of the same")
        rc, out = self.run_script()
        self.assertEqual(rc, 1)
        self.assertIn("results/linux/T2.md says 468", out)

    def test_generated_page_and_thousands_separator(self):
        self.edit("docs/index.html", "0 of 5,398", "3 of 5,398")
        rc, out = self.run_script()
        self.assertEqual(rc, 1)
        self.assertIn("docs/index.html", out)

    def test_metric_missing_from_readme_fails(self):
        self.edit("README.md", "8 of 11 programs", "most programs")
        rc, out = self.run_script()
        self.assertEqual(rc, 1)
        self.assertIn("no '8 of 11'", out)

    def test_changed_source_exits_2(self):
        self.edit("results/qnx/serangan.md", "attacks refused", "attacks blocked")
        rc, out = self.run_script()
        self.assertEqual(rc, 2)
        self.assertIn("source changed", out)

    def test_larger_total_is_not_a_quote(self):
        # "6 of 60" is not a quote of the 6-program count
        self.edit("README.md", "# Fixture", "# Fixture 5 of 60 and 21 of 210")
        rc, out = self.run_script()
        self.assertEqual(rc, 0, out)

    def test_config_names_existing_results(self):
        for metric in self.conf["metrics"]:
            self.assertTrue((ROOT / metric["file"]).exists(), metric["file"])


if __name__ == "__main__":
    unittest.main()
