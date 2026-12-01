# SPDX-License-Identifier: GPL-3.0-only
"""scripts/codelab-html.py: codelab Markdown to the static HTML pages under docs/ (ADR 0019)."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ch = load("codelab_html", "codelab-html.py")
ca = load("codelab_arahan_for_html", "codelab-arahan.py")

PAGE = """id: demo
summary: A <short> page.
status: draft

<!--
a comment over
two lines
-->

# Demo title

## First step
Duration: 2:30

Some `code`, **bold** and a [link](https://example.org/a?b=1).

<!-- t5: target -->
```sh
echo "<b>" && cat x
```

1. one
   continued
2. two

### What you should see

A result.

## Second
Duration: 3:00

- a
- b
"""

LABELS = json.loads((REPO / "codelab" / "site" / "site.json").read_text())["labels"]["en"]


class Parse(unittest.TestCase):
    def test_header_steps_and_durations(self):
        meta, title, steps = ch.parse(PAGE)
        self.assertEqual(meta["status"], "draft")
        self.assertEqual(title, "Demo title")
        self.assertEqual([s["title"] for s in steps], ["First step", "Second"])
        self.assertEqual([s["seconds"] for s in steps], [150, 180])

    def test_comments_dropped_code_kept(self):
        _, _, steps = ch.parse(PAGE)
        kinds = [k for k, _ in steps[0]["blocks"]]
        self.assertEqual(kinds, ["p", "code", "ol", "h3", "p"])
        self.assertNotIn("t5", json.dumps(steps))
        self.assertEqual(steps[0]["blocks"][1][1], ("sh", 'echo "<b>" && cat x'))
        self.assertEqual(steps[0]["blocks"][2][1], ["one continued", "two"])

    def test_text_before_first_step_is_an_error(self):
        with self.assertRaises(ch.PageError):
            ch.parse("id: x\n\n# T\n\nstray text\n\n## S\nDuration: 1:00\n")

    def test_unclosed_fence_is_an_error(self):
        with self.assertRaises(ch.PageError):
            ch.parse("id: x\n\n# T\n\n## S\n```sh\necho\n")


class Render(unittest.TestCase):
    def test_inline_escapes_and_links(self):
        self.assertEqual(ch.inline("a <b> `<c>` **d**"), "a &lt;b&gt; <code>&lt;c&gt;</code> <strong>d</strong>")
        self.assertIn('href="https://example.org/a?b=1"', ch.inline("[x](https://example.org/a?b=1)"))

    def test_script_links_refused(self):
        with self.assertRaises(ch.PageError):
            ch.inline("[x](javascript:alert(1))")

    def test_see_section_and_code_escape(self):
        _, _, steps = ch.parse(PAGE)
        out = ch.render_blocks(steps[0]["blocks"], LABELS, REPO)
        self.assertIn('<section class="see">\n<h3>What you should see</h3>\n<p>A result.</p>\n</section>', out)
        self.assertIn('<code>echo "&lt;b&gt;" &amp;&amp; cat x</code>', out)
        self.assertIn('class="code has-copy"', out)

    def test_missing_image_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ch.PageError):
                ch.render_blocks([("img", ("alt", "img/none.png"))], LABELS, Path(tmp))
            Path(tmp, "img").mkdir()
            Path(tmp, "img", "a.png").write_bytes(b"x")
            out = ch.render_blocks([("img", ("A <b>", "img/a.png"))], LABELS, Path(tmp))
            self.assertIn('alt="A &lt;b&gt;"', out)

    def test_minutes(self):
        self.assertEqual(ch.minutes(180, "min"), "3 min")
        self.assertEqual(ch.minutes(150, "min"), "2:30 min")


class RealPages(unittest.TestCase):
    """The committed HTML is what the sources give, and it carries what the page promises."""

    def test_committed_pages_are_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = ch.main(["--check"])
        self.assertEqual(rc, 0, err.getvalue())

    def test_english_page_matches_its_source(self):
        source = (REPO / "codelab" / "en" / "run-openplc-on-qnx.md").read_text()
        page = (REPO / "docs" / "codelab" / "en" / "index.html").read_text()
        steps = ca.parse(source)
        self.assertEqual(page.count('<section class="step"'), len(steps.steps))
        self.assertNotIn("t5:", page)
        self.assertIn("not for controlling real machinery", page)
        for src in ("img/tank-on-qnx.png", "../fonts/barlow-semi-condensed-700-latin.woff2"):
            self.assertIn(src, page)
        self.assertTrue((REPO / "docs" / "codelab" / "fonts" / "OFL.txt").is_file())

    def test_index_links_the_codelab(self):
        page = (REPO / "docs" / "index.html").read_text()
        self.assertIn('href="codelab/en/index.html"', page)
        self.assertIn("QNX Global Hackathon", page)


if __name__ == "__main__":
    unittest.main()
