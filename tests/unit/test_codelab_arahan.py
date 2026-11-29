# SPDX-License-Identifier: GPL-3.0-only
"""scripts/codelab-arahan.py: t5 markers on codelab command blocks and the T5 script (ADR 0008)."""
import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "codelab" / "en" / "run-openplc-on-qnx.md"


def load():
    spec = importlib.util.spec_from_file_location("codelab_arahan", REPO / "scripts" / "codelab-arahan.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ca = load()

GOOD = """# Title

## One
Duration: 2:00

<!-- t5: replace get_repo -->
```sh
git clone https://example.invalid/repo.git
```

<!-- t5: target -->
```sh
echo first
echo second
```

```text
plain output, no marker needed
```

## Two
Duration: 1:30

<!-- t5: skip opens a browser -->
```sh
xdg-open http://localhost:8080
```

<!-- t5: target -->
```bash
echo third
```
"""


class Parse(unittest.TestCase):
    def test_good_page(self):
        page = ca.parse(GOOD)
        self.assertEqual(page.errors, [])
        self.assertEqual(page.steps, ["One", "Two"])
        self.assertEqual(page.seconds, 210)
        self.assertEqual([(b.step, b.kind, b.arg) for b in page.blocks],
                         [(1, "replace", "get_repo"), (1, "target", ""), (2, "skip", "opens a browser"), (2, "target", "")])
        self.assertEqual(page.blocks[1].body, ["echo first", "echo second"])

    def errors(self, text):
        return ca.parse(text, "p.md").errors

    def test_shell_block_without_marker(self):
        self.assertEqual(self.errors("## S\n```sh\nls\n```\n"),
                         ["p.md:2: shell block has no '<!-- t5: ... -->' marker above it"])

    def test_marker_above_plain_block(self):
        self.assertIn("p.md:2: marker is above a 'text' block, not a shell block",
                      self.errors("## S\n<!-- t5: target -->\n```text\nls\n```\n"))

    def test_marker_must_touch_its_block(self):
        errs = self.errors("## S\n<!-- t5: target -->\nsome prose\n```sh\nls\n```\n")
        self.assertIn("p.md:2: marker is not directly above a fenced block", errs)
        self.assertIn("p.md:4: shell block has no '<!-- t5: ... -->' marker above it", errs)

    def test_bad_markers(self):
        self.assertEqual(self.errors("<!-- t5: skip -->\n```sh\nls\n```\n")[0], "p.md:1: 'skip' needs a reason")
        self.assertEqual(self.errors("<!-- t5: replace Get-Repo -->\n```sh\nls\n```\n")[0],
                         "p.md:1: 'replace' needs one key of lowercase letters, digits and '_'")
        self.assertEqual(self.errors("<!-- t5: target now -->\n```sh\nls\n```\n")[0], "p.md:1: 'target' takes no argument")
        self.assertEqual(self.errors("<!-- t5: host -->\n```sh\nls\n```\n")[0],
                         "p.md:1: unknown marker kind 'host' (target, replace or skip)")

    def test_prompt_is_refused(self):
        self.assertEqual(self.errors("<!-- t5: target -->\n```sh\n$ ls\n```\n"),
                         ["p.md:3: remove the '$ ' prompt so the line can be copied"])

    def test_shell_comment_is_fine(self):
        self.assertEqual(self.errors("<!-- t5: target -->\n```sh\n# list files\nls\n```\n"), [])

    def test_unclosed_and_dangling(self):
        self.assertEqual(self.errors("<!-- t5: target -->\n```sh\nls\n"), ["p.md:2: fenced block is never closed"])
        self.assertEqual(self.errors("text\n<!-- t5: target -->\n"), ["p.md:2: marker at the end of the page has no block"])


class Limits(unittest.TestCase):
    def test_ranges(self):
        page = ca.parse(GOOD)
        self.assertEqual(ca.limits(page, (2, 2), (3, 4)), [])
        self.assertEqual(ca.limits(page, (10, 12), (45, 60), "p.md"),
                         ["p.md: 2 steps, expected 10 to 12", "p.md: total duration 3 min, expected 45 to 60"])

    def test_span(self):
        self.assertEqual(ca.span("10-12"), (10, 12))
        for bad in ("12-10", "10", "a-b"):
            with self.assertRaises(Exception):
                ca.span(bad)


class Emit(unittest.TestCase):
    def test_script(self):
        script = ca.emit(ca.parse(GOOD), "page.md")
        self.assertTrue(script.startswith("#!/bin/sh\n"))
        self.assertIn("set -eu", script)
        self.assertIn("t5_replace_get_repo\n", script)
        self.assertNotIn("git clone", script)
        self.assertNotIn("xdg-open", script)
        self.assertLess(script.index("echo first"), script.index("echo third"))

    def test_quote_in_title_stays_valid(self):
        script = ca.emit(ca.parse("## It's here\n<!-- t5: target -->\n```sh\ntrue\n```\n"), "p.md")
        self.assertIn("echo '== step 1: Its here (line 3)'", script)


class RealPage(unittest.TestCase):
    """The EN codelab follows PRD 4.10: 10-12 steps, 45-60 minutes, every shell block marked."""

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ca.main([str(PAGE), *args])
        return code, out.getvalue(), err.getvalue()

    def test_check_passes(self):
        code, out, err = self.run_main("--check")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("OK", out)

    def test_page_shape(self):
        page = ca.parse(PAGE.read_text(encoding="utf-8"))
        kinds = {b.kind for b in page.blocks}
        self.assertIn("target", kinds)
        self.assertIn("replace", kinds)
        self.assertIn("educational prototype, not for controlling real machinery", PAGE.read_text().lower())

    def test_emitted_script_parses(self):
        code, out, _ = self.run_main("--emit")
        self.assertEqual(code, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t5.sh"
            path.write_text(out)
            result = subprocess.run(["sh", "-n", str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_broken_page_exits_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.md"
            path.write_text("## S\nDuration: 1:00\n```sh\nls\n```\n")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(ca.main([str(path), "--check", "--steps", "1-1", "--minutes", "1-1"]), 1)
        self.assertIn("marker above it", err.getvalue())


if __name__ == "__main__":
    unittest.main()
