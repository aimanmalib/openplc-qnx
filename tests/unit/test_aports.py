# SPDX-License-Identifier: GPL-3.0-only
"""aports/ holds only recipes the qnx-ports tree lacks, and its README names exactly those (ADR 0029)."""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXTRA = REPO / "aports" / "extra"
# Packages merged into qnx-ports/aports; a local copy would duplicate them.
UPSTREAM = {"python3-dotenv": "#947"}


class AportsTest(unittest.TestCase):
    def setUp(self):
        self.pkgs = sorted(p.name for p in EXTRA.iterdir() if (p / "APKBUILD").is_file())
        self.readme = (REPO / "aports" / "README.md").read_text(encoding="utf-8")

    def test_no_copy_of_an_upstream_package(self):
        for name, pr in UPSTREAM.items():
            self.assertNotIn(name, self.pkgs, f"{name} is upstream ({pr}); drop the local recipe")
            self.assertIn(pr, self.readme)

    def test_readme_title_names_each_recipe(self):
        title = self.readme.splitlines()[0]
        self.assertEqual(sorted(re.findall(r"python3-[a-z0-9]+", title)), self.pkgs)

    def test_recipes_are_new_packages_with_checksums(self):
        for name in self.pkgs:
            text = (EXTRA / name / "APKBUILD").read_text(encoding="utf-8")
            self.assertIn(f"pkgname={name}\n", text)
            self.assertIn("pkgrel=0\n", text)
            self.assertIn('sha512sums="', text)


if __name__ == "__main__":
    unittest.main()
