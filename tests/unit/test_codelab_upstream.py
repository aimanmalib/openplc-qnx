# SPDX-License-Identifier: GPL-3.0-only
"""scripts/codelab-upstream.py: the English codelab in the qnx/codelabs layout."""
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


cu = load("codelab_upstream", "codelab-upstream.py")

CONF = {
    "page": "codelab/en/demo.md",
    "images": "docs/codelab/en",
    "feedback_link": "https://example.org/issues",
    "other_language": "Also in Malay: [here]({url}).",
    "other_language_url": "https://example.org/ms/",
}

PAGE = """id: demo
title: Demo
published: 2026-01-01
status: published
feedback_link: https://example.org/old

<!--
internal marker
-->

# Demo

## Overview
Duration: 1:00

Intro.

## Step two
Duration: 1:00

<!-- t5: target -->
```sh
echo hi
```

![A tank](img/tank.png)
"""


class Convert(unittest.TestCase):
    def setUp(self):
        self.md, self.images = cu.convert(PAGE, "2026-12-14", CONF)

    def test_metadata_published_and_feedback_link_replaced(self):
        head = self.md.split("\n\n", 1)[0]
        self.assertIn("published: 2026-12-14", head)
        self.assertIn("feedback_link: https://example.org/issues", head)
        self.assertNotIn("2026-01-01", head)
        self.assertIn("id: demo", head)

    def test_comments_dropped(self):
        self.assertNotIn("<!--", self.md)
        self.assertIn("```sh\necho hi\n```", self.md)

    def test_image_flattened(self):
        self.assertEqual(self.images, ["img/tank.png"])
        self.assertIn("![A tank](tank.png)", self.md)

    def test_other_language_line_closes_overview(self):
        overview = self.md.split("## Overview", 1)[1].split("## Step two", 1)[0]
        self.assertIn("Also in Malay: [here](https://example.org/ms/).", overview)
        self.assertEqual(self.md.count("Also in Malay"), 1)

    def test_bad_date_refused(self):
        with self.assertRaises(cu.UpstreamError):
            cu.convert(PAGE, "14 Dec", CONF)

    def test_absolute_image_refused(self):
        with self.assertRaises(cu.UpstreamError):
            cu.convert(PAGE.replace("img/tank.png", "https://x.org/t.png"), "2026-12-14", CONF)

    def test_id_and_title_replaced_when_given(self):
        md, _ = cu.convert(PAGE, "2026-12-14", {**CONF, "id": "new-id", "title": "New title"})
        head, body = md.split("\n\n", 1)
        self.assertEqual(head.splitlines()[:2], ["id: new-id", "title: New title"])
        self.assertIn("\n# New title\n", "\n" + body)
        self.assertNotIn("# Demo\n", body)
        self.assertEqual(body.count("\n# "), 0)

    def test_id_and_title_kept_without_override(self):
        head = self.md.split("\n\n", 1)[0]
        self.assertEqual(head.splitlines()[:2], ["id: demo", "title: Demo"])
        self.assertIn("# Demo\n", self.md)

    def test_retitle_needs_a_heading(self):
        with self.assertRaises(cu.UpstreamError):
            cu.convert(PAGE.replace("# Demo\n", ""), "2026-12-14", {**CONF, "title": "T"})

    def test_missing_metadata_refused(self):
        with self.assertRaises(cu.UpstreamError):
            cu.convert(PAGE.replace("status: published\n", ""), "2026-12-14", CONF)


class Pages(unittest.TestCase):
    BLOCK = {"images": "i", "feedback_link": "f",
             "pages": [{"page": "a.md", "id": "a"}, {"page": "b.md", "id": "b", "images": "j"}]}

    def test_shared_keys_merged_page_keys_win(self):
        got = cu.pages(self.BLOCK)
        self.assertEqual([c["id"] for c in got], ["a", "b"])
        self.assertEqual([c["images"] for c in got], ["i", "j"])
        self.assertTrue(all(c["feedback_link"] == "f" and "pages" not in c for c in got))

    def test_only_one_id(self):
        self.assertEqual([c["page"] for c in cu.pages(self.BLOCK, "b")], ["b.md"])
        with self.assertRaises(cu.UpstreamError):
            cu.pages(self.BLOCK, "nope")


class Write(unittest.TestCase):
    def test_folder_named_after_conf_id(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
            root, out = Path(root), Path(out)
            (root / "codelab/en").mkdir(parents=True)
            (root / "codelab/en/demo.md").write_text(PAGE.replace("![A tank](img/tank.png)\n", ""))
            (out / "markdown").mkdir()
            written = cu.write(out, "2026-12-14", {**CONF, "id": "other"}, root=root)
            self.assertEqual([p.relative_to(out).as_posix() for p in written], ["markdown/other/other.md"])
            self.assertTrue(written[0].read_text().startswith("id: other\n"))


    def test_writes_only_markdown_folder(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
            root, out = Path(root), Path(out)
            (root / "codelab/en").mkdir(parents=True)
            (root / "codelab/en/demo.md").write_text(PAGE)
            (root / "docs/codelab/en/img").mkdir(parents=True)
            (root / "docs/codelab/en/img/tank.png").write_bytes(b"png")
            (out / "markdown").mkdir()
            written = cu.write(out, "2026-12-14", CONF, root=root)
            self.assertEqual(sorted(p.relative_to(out).as_posix() for p in written),
                             ["markdown/demo/demo.md", "markdown/demo/tank.png"])
            self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()),
                             ["markdown/demo/demo.md", "markdown/demo/tank.png"])

    def test_missing_image_refused(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as out:
            root = Path(root)
            (root / "codelab/en").mkdir(parents=True)
            (root / "codelab/en/demo.md").write_text(PAGE)
            with self.assertRaises(cu.UpstreamError):
                cu.write(out, "2026-12-14", CONF, root=root)

    def test_main_refuses_non_checkout(self):
        with tempfile.TemporaryDirectory() as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cu.main(["--out", out, "--published", "2026-12-14"]), 2)


class RealPage(unittest.TestCase):
    """The committed English pages convert: shape only, no wording locked."""

    def test_repo_pages_convert(self):
        block = json.loads((REPO / "codelab/site/site.json").read_text())["upstream"]
        confs = cu.pages(block)
        self.assertGreaterEqual(len(confs), 2)
        self.assertEqual(len({c["id"] for c in confs}), len(confs))
        for conf in confs:
            text = (REPO / conf["page"]).read_text()
            md, images = cu.convert(text, "2026-12-14", conf)
            self.assertEqual(md.split("\n", 1)[0], f"id: {conf['id']}")
            self.assertNotIn("<!--", md)
            self.assertEqual(md.count(conf["other_language_url"]), 1)
            for rel in images:
                self.assertTrue((REPO / conf["images"] / rel).is_file(), rel)


if __name__ == "__main__":
    unittest.main()
