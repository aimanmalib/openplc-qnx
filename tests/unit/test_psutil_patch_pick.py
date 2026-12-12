# SPDX-License-Identifier: GPL-3.0-only
"""port/qnx/psutil-patch.sh picks the QNX psutil fix that fits the installed package.

qnx-ports/aports#951 moved the python3-psutil package from tag qnx-release-7.2.2-r1 to
qnx-7.2.2_alpha3. The fixture is _psqnx.py at r1 (BSD-3-Clause, tests/fixtures/psutil/LICENSE);
the alpha3 file is built from it with the upstream diff between the two tags."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PORT = REPO / "port" / "qnx"
FIX = REPO / "tests" / "fixtures" / "psutil"


def code(text):
    """The file without comment lines, so two patches that differ only in comments compare equal."""
    return [line for line in text.splitlines() if not line.strip().startswith("#")]


@unittest.skipUnless(shutil.which("patch"), "patch is not installed")
class PickTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def package(self, tag):
        pkg = self.tmp / tag / "psutil"
        pkg.mkdir(parents=True)
        shutil.copy(FIX / "_psqnx.py.r1", pkg / "_psqnx.py")
        if tag == "alpha3":
            subprocess.run(["patch", "-p1", "-s", "-i", str(FIX / "r1-to-alpha3.diff")],
                           cwd=pkg.parent, check=True)
        site = self.tmp / tag / "site"
        site.mkdir()
        return pkg, site

    def pick(self, tag):
        pkg, site = self.package(tag)
        run = subprocess.run(["sh", str(PORT / "psutil-patch.sh"), str(pkg), str(site)],
                             capture_output=True, text=True)
        return run, site / "psutil" / "_psqnx.py"

    def test_r1_package_gets_the_first_patch(self):
        run, out = self.pick("r1")
        self.assertEqual((run.returncode, run.stdout.strip()), (0, "psutil-qnx.patch"), run.stderr)

    def test_alpha3_package_gets_the_alpha3_patch(self):
        run, out = self.pick("alpha3")
        self.assertEqual((run.returncode, run.stdout.strip()), (0, "psutil-qnx-alpha3.patch"), run.stderr)

    def test_both_packages_end_with_the_same_code(self):
        _, r1 = self.pick("r1")
        _, a3 = self.pick("alpha3")
        self.assertEqual(code(r1.read_text()), code(a3.read_text()))

    def test_patched_code_has_every_fix(self):
        _, a3 = self.pick("alpha3")
        text = a3.read_text()
        self.assertIn("procbasicinfo_map['parent_pid']", text)
        self.assertNotIn("self.self.", text)
        self.assertNotIn("'utime'] / CLOCK_TICKS]", text)
        self.assertIn('getattr(cext, "proc_is_zombie", None)', text)

    def test_unknown_version_fails_and_leaves_no_copy(self):
        pkg, site = self.package("r1")
        (pkg / "_psqnx.py").write_text("# an unknown psutil\n")
        run = subprocess.run(["sh", str(PORT / "psutil-patch.sh"), str(pkg), str(site)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("no psutil patch applies", run.stderr)
        self.assertFalse((site / "psutil").exists())


class InstallerTest(unittest.TestCase):
    def test_installer_uses_the_picker(self):
        text = (PORT / "install-qnx.sh").read_text()
        self.assertIn('sh "$HERE/psutil-patch.sh"', text)
        self.assertNotRegex(text, r"patch -p1 < \"\$HERE/psutil-qnx\.patch\"")

    def test_alpha3_patch_names_its_base(self):
        text = (PORT / "psutil-qnx-alpha3.patch").read_text()
        self.assertIn("5b4c8c0f6fcd6b05e43d94fb776a1e972dd4f9af", text)
        self.assertRegex(text, re.escape("--- a/psutil/_psqnx.py\n+++ b/psutil/_psqnx.py\n"))


if __name__ == "__main__":
    unittest.main()
