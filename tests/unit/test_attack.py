# SPDX-License-Identifier: GPL-3.0-only
"""Attack matrix (ADR 0041), host side: the probe's cases, the table made from a log, the settings,
and the two fixes the matrix found (watchdog control by another user, a database readable by all)."""

import importlib.util
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def conf():
    out = {}
    for line in (REPO / "port" / "qnx" / "openplc-qnx.conf").read_text().splitlines():
        m = re.match(r"^([A-Z_]+)=(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip('"')
    return out


CTX = {"devfs": "/dev/openplc", "core": 11, "server": 12, "watchdog": 13, "slm": 14, "slm_dev": "/dev/slm-x",
       "service": "svc", "wd_name": "wd", "wd_state": "/s.json", "generated": "/g", "resmgr_conf": "/g/c.json",
       "tls_key": "/k.pem", "database": "/db", "webserver": "/w", "conf": "/etc/c", "free_low_port": 503,
       "url": "https://127.0.0.1:1"}

LOG = """# uname -a: QNX qnxqemu 8.0.0 x86pc x86_64
# upstream: v4.3.2 abc
# repo: 0123
## attacker: user 1102:1102, no abilities
# role attacker: uid 1102, euid 1102
CASE\twrite an output\trefused\tEACCES\topen /dev/openplc/qx/0.0 for writing
CASE\tstop the PLC without logging in\trefused\tHTTP 401\tGET /api/stop-plc, no token
## runtime taken over: user 1100:1100 with the service's abilities
CASE\tbecome root\tALLOWED\t-\tsetuid(0)
## after the attacks
PASS the PLC is RUNNING
FAIL no watchdog trip
"""


class ProbeCases(unittest.TestCase):
    def setUp(self):
        self.probe = load("attack-probe")

    def test_at_least_ten_attacks_and_three_roles(self):
        counts = {r: len(list(self.probe.cases(r, CTX))) for r in ("attacker", "advisor", "runtime")}
        self.assertGreaterEqual(sum(counts.values()), 10)
        self.assertTrue(all(counts.values()), counts)

    def test_listing_the_cases_runs_none_of_them(self):
        for role in ("attacker", "advisor", "runtime"):
            for name, what, attempt in self.probe.cases(role, CTX):
                self.assertTrue(callable(attempt), name)
                self.assertTrue(name and what)

    def test_case_names_unique_per_role(self):
        for role in ("attacker", "advisor", "runtime"):
            names = [n for n, _, _ in self.probe.cases(role, CTX)]
            self.assertEqual(len(names), len(set(names)), role)

    def test_the_plan_list_is_covered(self):
        names = " | ".join(n for n, _, _ in self.probe.cases("attacker", CTX))
        for word in ("write an output", "kill the PLC core", "read the core's memory", "bind a port below 1024",
                     "map physical memory", "give itself an ability", "change /dev/openplc's config",
                     "replace the program", "become root", "take over the watchdog", "disarm the watchdog"):
            self.assertIn(word, names)

    def test_a_refusal_is_named_by_errno(self):
        allowed, detail = self.probe.os_call(self.probe.open_for("/nonexistent-dir/x", "w"))
        self.assertFalse(allowed)
        self.assertEqual(detail, "ENOENT")

    def test_unknown_role_refused(self):
        with self.assertRaises(SystemExit):
            list(self.probe.cases("root", CTX))


class Table(unittest.TestCase):
    def test_rows_and_counts_come_from_the_log(self):
        md = load("attack-table").render(LOG)
        self.assertIn("**2 of 3 attacks refused.**", md)
        self.assertIn("| 1 | attacker | write an output | open /dev/openplc/qx/0.0 for writing | refused | refused | `EACCES` |", md)
        self.assertIn("| 3 | runtime | become root | setuid(0) | refused | ALLOWED | `-` |", md)
        self.assertIn("- FAIL no watchdog trip", md)
        self.assertIn("- uname -a: QNX qnxqemu", md)

    def test_no_times_in_the_table(self):
        md = load("attack-table").render(LOG)
        self.assertNotRegex(md, r"[0-9] ?(ms|µs|us)\b")


class Settings(unittest.TestCase):
    def test_attacker_is_nobody_else(self):
        c = conf()
        ids = {c["OPENPLC_ATTACKER_ID"], c["OPENPLC_NONROOT_ID"], c["OPENPLC_ADVISOR_ID"]}
        self.assertEqual(len(ids), 3)
        self.assertRegex(c["OPENPLC_ATTACKER_ID"], r"^[1-9][0-9]*:[1-9][0-9]*$")

    def test_data_directory_closed_at_every_start(self):
        self.assertEqual(conf()["OPENPLC_DATA_DIR_MODE"], "0700")
        ctl = (REPO / "port" / "qnx" / "openplc-ctl.sh").read_text()
        run = ctl[ctl.index("ctl_run() {"):]
        run = run[:run.index("\n}\n")]
        self.assertIn('chmod "${OPENPLC_DATA_DIR_MODE:-0700}" "$OPENPLC_PERSISTENT_DATA_DIR"', run)
        # before the server starts, as root or not
        self.assertLess(run.index("chmod"), run.index('case "${OPENPLC_SERVICE_USER'))


class WatchdogControl(unittest.TestCase):
    def test_register_and_disarm_check_the_sender(self):
        src = (REPO / "port" / "qnx" / "watchdog" / "openplc-wd.c").read_text()
        guard = src.index("!client_allowed(info.scoid)")
        self.assertLess(guard, src.index("else if (msg.type == QNX_WD_MSG_REGISTER)"))
        self.assertIn("ConnectClientInfo(scoid", src)
        self.assertIn("MsgError(rcvid, EPERM)", src)


if __name__ == "__main__":
    unittest.main()
