# SPDX-License-Identifier: GPL-3.0-only
"""The Pages workflow (ADR 0060): publishes docs/ only after the repository is public,
and every page it publishes links only to files that exist in docs/."""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"
DOCS = ROOT / "docs"
PAGES = ("index.html", "demo/index.html", "codelab/en/index.html", "codelab/ms/index.html",
         "codelab/en/resmgr-safe-state/index.html")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src", "poster", "data") and value:
                self.refs.append(value)
            elif name == "srcset" and value:
                self.refs += [part.split()[0] for part in value.split(",") if part.strip()]


def local_refs(page):
    parser = Links()
    parser.feed(page.read_text(encoding="utf-8"))
    for ref in parser.refs:
        parts = urlsplit(ref)
        if parts.scheme or ref.startswith(("//", "#", "mailto:", "data:")) or not parts.path:
            continue
        yield ref, unquote(parts.path)


def resolve(page, path):
    base = DOCS if path.startswith("/") else page.parent
    target = (base / path.lstrip("/")).resolve()
    return target / "index.html" if path.endswith("/") or target.is_dir() else target


class PagesWorkflow(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_uploads_docs_and_deploys(self):
        self.assertRegex(self.text, r"uses: actions/upload-pages-artifact@")
        self.assertRegex(self.text, r"(?m)^\s+path: docs$")
        self.assertRegex(self.text, r"uses: actions/deploy-pages@")

    def test_triggers_permissions_and_concurrency(self):
        self.assertRegex(self.text, r"(?m)^on:\n  push:\n    branches: \[main\]\n  workflow_dispatch:")
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents: read\n  pages: write\n  id-token: write$")
        self.assertRegex(self.text, r"(?m)^concurrency:\n  group: pages$")

    def test_skipped_while_the_repository_is_private(self):
        self.assertIn("if: ${{ !github.event.repository.private }}", self.text)

    def test_no_secrets_and_no_target_or_lab(self):
        self.assertNotRegex(self.text, r"secrets\.")
        self.assertNotRegex(self.text.lower(),
                            r"qnx\.com|myqnx|qsti|qnxsdp|\bqcc\b|\.ifs\b|vmdk|\bssh\b")

    def test_actions_pinned_by_full_sha(self):
        uses = re.findall(r"uses:\s*(\S+)", self.text)
        self.assertEqual(len(uses), 3)
        for ref in uses:
            self.assertRegex(ref, r"@[0-9a-f]{40}$", ref)


class PublishedTree(unittest.TestCase):
    def test_every_page_exists(self):
        for name in PAGES:
            self.assertTrue((DOCS / name).is_file(), name)

    def test_every_local_link_resolves_inside_docs(self):
        root = DOCS.resolve()
        for name in PAGES:
            page = DOCS / name
            for ref, path in local_refs(page):
                target = resolve(page, path)
                self.assertTrue(target.is_relative_to(root), f"{name}: {ref} leaves docs/")
                self.assertTrue(target.is_file(), f"{name}: {ref} -> missing {target.relative_to(root)}")

    def test_a_missing_file_is_caught(self):
        page = DOCS / "index.html"
        self.assertFalse(resolve(page, "no-such-file.png").is_file())
        self.assertEqual(resolve(page, "demo/"), (DOCS / "demo" / "index.html").resolve())

    def test_no_target_binaries_are_published(self):
        for path in DOCS.rglob("*"):
            if path.is_file():
                head = path.read_bytes()[:4]
                self.assertNotEqual(head, b"\x7fELF", path)
                self.assertNotIn(path.suffix.lower(), {".ifs", ".vmdk", ".qcow2", ".img", ".so"}, path)


if __name__ == "__main__":
    unittest.main()
