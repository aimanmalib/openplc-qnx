# SPDX-License-Identifier: GPL-3.0-only
"""Tests for scripts/rtclient.py: the stored lab admin used by scripts/qnx-check.sh."""
import importlib.util
import json
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
spec = importlib.util.spec_from_file_location("rtclient", REPO / "scripts" / "rtclient.py")
rtclient = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rtclient)


class FakeRuntime(rtclient.Runtime):
    """Answers create-user and login like the runtime: one first admin, then logins."""

    def __init__(self, users=None):
        super().__init__("https://127.0.0.1:1")
        self.users = dict(users or {})
        self.calls = []

    def call(self, method, path, body=None, content_type=None):
        self.calls.append(path)
        if path == "create-user":
            if self.users:
                return 401, {"msg": "Missing Authorization Header"}
            self.users[body["username"]] = body["password"]
            return 201, {"msg": "created"}
        if path == "login":
            if self.users.get(body["username"]) == body["password"]:
                return 200, {"access_token": "jwt"}
            return 401, {"msg": "Bad credentials"}
        raise AssertionError(path)


class AdminTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.state = self.tmp / "state" / "runtime-admin.json"

    def test_first_run_creates_and_stores_private_file(self):
        rt = FakeRuntime()
        line = rt.admin(self.state)
        self.assertEqual(rt.token, "jwt")
        self.assertIn("HTTP 201", line)
        saved = json.loads(self.state.read_text())
        self.assertEqual(rt.users[saved["user"]], saved["password"])
        self.assertNotIn(saved["password"], line)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o600)

    def test_second_run_reuses_the_stored_admin(self):
        FakeRuntime().admin(self.state)
        saved = json.loads(self.state.read_text())
        rt = FakeRuntime({saved["user"]: saved["password"]})
        line = rt.admin(self.state)
        self.assertEqual(rt.token, "jwt")
        self.assertEqual(rt.calls, ["login"])
        self.assertIn("stored admin", line)

    def test_wiped_runtime_gets_a_new_admin(self):
        FakeRuntime().admin(self.state)
        old = json.loads(self.state.read_text())["password"]
        rt = FakeRuntime()
        rt.admin(self.state)
        self.assertEqual(rt.token, "jwt")
        self.assertNotEqual(json.loads(self.state.read_text())["password"], old)

    def test_other_admin_is_refused_and_file_kept(self):
        FakeRuntime().admin(self.state)
        before = self.state.read_text()
        rt = FakeRuntime({"someone": "else"})
        rt.admin(self.state)
        self.assertIsNone(rt.token)
        self.assertEqual(self.state.read_text(), before)


if __name__ == "__main__":
    unittest.main()
