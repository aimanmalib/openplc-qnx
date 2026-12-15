# SPDX-License-Identifier: GPL-3.0-only
"""aports/ holds only recipes the qnx-ports tree lacks, and its README names exactly those (ADR 0029)."""
import hashlib
import re
import subprocess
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
        self.assertEqual(sorted(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", title.split(":", 1)[1])), self.pkgs)

    def test_recipes_are_new_packages_with_checksums(self):
        for name in self.pkgs:
            text = (EXTRA / name / "APKBUILD").read_text(encoding="utf-8")
            self.assertIn(f"pkgname={name}\n", text)
            self.assertIn("pkgrel=0\n", text)
            self.assertIn('sha512sums="', text)


    def test_build_logs_carry_no_timing(self):
        # abuild prints the build's elapsed time; QNX timing figures stay out of results/ (QDL 4.6(i)).
        for log in sorted((REPO / "results" / "qnx").glob("apk-*.log")):
            self.assertNotIn("elapsed time", log.read_text(encoding="utf-8"), log.name)


class PymodbusCheckTest(unittest.TestCase):
    """check() of python3-pymodbus as the review of qnx-ports/aports#984 asked (ADR 0066)."""

    def setUp(self):
        self.text = (EXTRA / "python3-pymodbus" / "APKBUILD").read_text(encoding="utf-8")

    def test_suite_runs_from_the_test_directory(self):
        self.assertNotIn("!check", self.text)
        body = self.text.split("check() {", 1)[1].split("\n}", 1)[0]
        self.assertRegex(body, r"\n\tcd test\n\t\.\./\.testenv/bin/python3 -m pytest$")

    def test_checkdepends_name_every_plugin_the_suite_uses(self):
        deps = self.text.split('checkdepends="', 1)[1].split('"', 1)[0].split()
        for name in ("aiohttp", "asyncio", "cov", "timeout", "xdist"):
            self.assertIn(f"python3-pytest-{name}", deps)


class OpenplcRuntimeAportTest(unittest.TestCase):
    """The openplc-runtime aport carries this repository's patch series unchanged (ADR 0058)."""

    def setUp(self):
        self.dir = EXTRA / "openplc-runtime"
        self.text = (self.dir / "APKBUILD").read_text(encoding="utf-8")

    def test_version_is_the_release_the_series_was_checked_on(self):
        pin = (REPO / "patches" / "v4.4.1.upstream").read_text(encoding="utf-8")
        tag = re.search(r"^tag=v(\S+)$", pin, re.M).group(1)
        self.assertIn(f"pkgver={tag}\n", self.text)

    def test_patches_are_the_series_byte_for_byte(self):
        # The aport applies every patch by name order; 0010 sits in patches/v4.4.0 and 0011 in patches/.
        series = sorted([*(REPO / "patches").glob("0*.patch"), *(REPO / "patches" / "v4.4.0").glob("0*.patch")],
                        key=lambda p: p.name)
        local = sorted(self.dir.glob("*.patch"))
        self.assertEqual([p.name for p in local], [p.name for p in series])
        for mine, ours in zip(local, series):
            self.assertEqual(mine.read_bytes(), ours.read_bytes(), mine.name)
            self.assertRegex(mine.read_text(encoding="utf-8"), r"(?m)^Upstream: https://github.com/Autonomy-Logic/")

    def test_every_local_source_is_listed_with_its_checksum(self):
        sums = {}
        for line in self.text.split('sha512sums="', 1)[1].split('"')[0].strip().splitlines():
            digest, name = line.split()
            sums[name] = digest
        local = sorted(p.name for p in self.dir.iterdir() if p.name != "APKBUILD")
        source = self.text.split('source="', 1)[1].split('"')[0]
        for name in local:
            self.assertIn(name, source)
            self.assertEqual(sums.get(name), hashlib.sha512((self.dir / name).read_bytes()).hexdigest(), name)
        ver = re.search(r"^pkgver=(\S+)$", self.text, re.M).group(1)
        self.assertIn(f"openplc-runtime-{ver}.tar.gz", sums)

    def test_launcher_is_posix_sh(self):
        launcher = self.dir / "openplc-runtime.sh"
        subprocess.run(["sh", "-n", str(launcher)], check=True)
        self.assertTrue(launcher.read_text(encoding="utf-8").startswith("#!/bin/sh\n"))


if __name__ == "__main__":
    unittest.main()
