# SPDX-License-Identifier: GPL-3.0-only
"""Tests for scripts/qnx-nonroot.sh (stretch R4, ADR 0025) without the QNX target.

The cases come from OPENPLC_NONROOT_ABILITIES in port/qnx/openplc-qnx.conf; the shape is checked
here (one case with none, one with all, one without each), not the ability names themselves.
"""
import os
import subprocess
import unittest
from pathlib import Path

from tests.unit.test_port_skeleton import read_conf

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "qnx-nonroot.sh"
CONF = REPO / "port" / "qnx" / "openplc-qnx.conf"


def cases(conf=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    if conf:
        env["OPENPLC_QNX_CONF"] = str(conf)
    out = subprocess.run(["bash", str(SCRIPT), "--cases"], env=env, capture_output=True,
                         text=True, check=True).stdout
    return [line.split("|", 1) for line in out.splitlines()]


class NonrootCasesTest(unittest.TestCase):
    def setUp(self):
        self.conf = read_conf(CONF)
        self.abilities = self.conf["OPENPLC_NONROOT_ABILITIES"].split()

    def test_conf_keys(self):
        self.assertRegex(self.conf["OPENPLC_NONROOT_ID"], r"^[1-9][0-9]*:[1-9][0-9]*$")
        self.assertTrue(self.abilities)
        # ADR 0035: the service runs as OPENPLC_NONROOT_ID with the measured abilities.
        self.assertEqual(self.conf["OPENPLC_SERVICE_USER"], "nonroot")

    def test_service_writable_paths_stay_in_the_prefix(self):
        paths = self.conf["OPENPLC_SERVICE_WRITABLE"].split() + self.conf["OPENPLC_SERVICE_OWN_DIRS"].split()
        self.assertIn("webserver/keyOPENPLC.pem", paths)
        for p in paths:
            self.assertFalse(p.startswith("/") or ".." in p.split("/"), p)

    def test_ctl_knows_both_service_users(self):
        ctl = (REPO / "port" / "qnx" / "openplc-ctl.sh").read_text()
        self.assertIn("root) exec", ctl)
        self.assertIn("nonroot) ;;", ctl)
        # One -A option per ability, the same shape the measured cases use.
        self.assertIn("-A nonroot,allow,inherit,%s ", ctl)

    def test_case_shape(self):
        got = cases()
        self.assertEqual(len(got), 2 + len(self.abilities))
        self.assertEqual(got[0], ["none", ""])
        self.assertEqual(got[1][0], "all")
        for name, opts in got[1:]:
            # One -A option per ability: QNX `on` refuses two ability names in one list.
            parts = opts.split()
            self.assertEqual(parts[0::2], ["-A"] * (len(parts) // 2))
            for spec in parts[1::2]:
                self.assertTrue(spec.startswith("nonroot,allow,inherit,"), spec)
                self.assertNotIn(",", spec[len("nonroot,allow,inherit,"):])
        all_specs = got[1][1].split()[1::2]
        self.assertEqual([s.rsplit(",", 1)[1] for s in all_specs], self.abilities)
        for (name, opts), left_out in zip(got[2:], self.abilities):
            self.assertEqual(name, f"without {left_out}")
            self.assertNotIn(f",{left_out}", opts)
            self.assertEqual(len(opts.split()) // 2, len(self.abilities) - 1)

    def test_cases_follow_the_conf(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            conf = Path(d) / "x.conf"
            text = CONF.read_text().replace(
                f'OPENPLC_NONROOT_ABILITIES="{self.conf["OPENPLC_NONROOT_ABILITIES"]}"',
                'OPENPLC_NONROOT_ABILITIES="priority"')
            conf.write_text(text)
            got = cases(conf)
        self.assertEqual([n for n, _ in got], ["none", "all", "without priority"])
        self.assertEqual(got[2][1], "")


if __name__ == "__main__":
    unittest.main()
