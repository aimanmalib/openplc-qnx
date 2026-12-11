# SPDX-License-Identifier: GPL-3.0-only
"""The Editor clip (ADR 0036): the steps file scripts/editor-clip.mjs plays, the log checker in
scripts/editor-clip.sh, and the rule that the runtime user's password never reaches the log."""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STEPS_FILE = ROOT / "demo" / "tank" / "video" / "editor-steps.json"
DRIVER = ROOT / "scripts" / "editor-clip.mjs"
SCRIPT = ROOT / "scripts" / "editor-clip.sh"


def driver_actions():
    match = re.search(r"const ACTIONS = \[([^\]]*)\]", DRIVER.read_text())
    return set(re.findall(r"'([a-z_]+)'", match.group(1)))


class StepsFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps = json.loads(STEPS_FILE.read_text())

    def test_mode_is_a_or_b_and_has_steps(self):
        self.assertIn(self.steps["mode"], ("a", "b"))
        self.assertEqual(set(self.steps["modes"]), {"a", "b"})
        for plan in self.steps["modes"].values():
            self.assertTrue(plan)

    def test_every_action_is_one_the_driver_implements(self):
        actions = driver_actions()
        for mode, plan in self.steps["modes"].items():
            for step in plan:
                self.assertIn(step["do"], actions, f"mode {mode} step {step['id']}")
        # Each action named in ACTIONS has its own case in the driver.
        text = DRIVER.read_text()
        for action in actions:
            self.assertIn(f"case '{action}'", text)

    def test_step_shape(self):
        for mode, plan in self.steps["modes"].items():
            ids = [s["id"] for s in plan]
            self.assertEqual(len(ids), len(set(ids)), f"mode {mode}: step ids repeat")
            for step in plan:
                self.assertIsInstance(step["record"], bool, step["id"])
                self.assertGreaterEqual(step.get("hold_s", 0), 0, step["id"])
                self.assertIn(step.get("timeout", "step"), self.steps["timeouts_s"], step["id"])

    def test_login_is_never_recorded(self):
        for plan in self.steps["modes"].values():
            logins = [s for s in plan if s["do"] == "login"]
            self.assertEqual(len(logins), 1)
            self.assertFalse(logins[0]["record"])

    def test_mode_a_uploads_from_the_editor_and_mode_b_over_rest(self):
        a = [s["do"] for s in self.steps["modes"]["a"]]
        b = [s["do"] for s in self.steps["modes"]["b"]]
        self.assertNotIn("rest_upload", a)
        self.assertIn("Build and upload", [s.get("item") for s in self.steps["modes"]["a"]])
        self.assertIn("rest_upload", b)

    def test_both_modes_end_on_live_values(self):
        for plan in self.steps["modes"].values():
            last = plan[-1]
            self.assertEqual(last["do"], "watch")
            self.assertTrue(last["record"])
            self.assertGreaterEqual(last["hold_s"], 15)

    def test_recorded_holds_fit_in_the_clip(self):
        clip = self.steps["clip"]
        self.assertTrue(30 <= clip["min_s"] < clip["max_s"] <= 60)
        for plan in self.steps["modes"].values():
            self.assertLessEqual(sum(s.get("hold_s", 0) for s in plan if s["record"]), clip["max_s"])

    def test_plant_io_is_one_plant_py_accepts(self):
        plant = (ROOT / "demo" / "tank" / "plant.py").read_text()
        choices = re.search(r'"--io", choices=\[([^\]]*)\]', plant).group(1)
        self.assertIn(f'"{self.steps["plant"]["io"]}"', choices)

    def test_no_host_paths(self):
        for path in (STEPS_FILE, DRIVER, SCRIPT):
            self.assertNotRegex(path.read_text(), r"/home/[a-z]", path.name)

    def test_recorded_frames_are_checked_for_host_paths(self):
        # The Editor's Console prints the project folder: a take under HOME put /home/... on screen.
        self.assertIn("/home/", self.steps["screen_text"]["forbidden"])
        self.assertIn("const leak = step.record ? await screenLeak(page) : ''", DRIVER.read_text())
        self.assertIn("process.env.HOME", DRIVER.read_text())

    def test_the_work_folder_is_outside_home(self):
        script = SCRIPT.read_text()
        self.assertRegex(script, r'work="\$\{CLIP_WORK_DIR:-/tmp/[^}]+\}"')
        self.assertIn('case "$work/" in "$HOME"/*', script)
        self.assertNotIn("clip-work", script)


class PasswordStaysOut(unittest.TestCase):
    def test_driver_uses_the_password_only_to_fill_the_login_field(self):
        lines = [ln.strip() for ln in DRIVER.read_text().splitlines() if re.search(r"\bpassword\b", ln)]
        allowed = (
            "//",
            "if (!saved.user || !saved.password)",
            "const { user, password } = admin()",
            "const secret = admin().password",
            "await page.getByPlaceholder('Enter password').fill(password)",
            "'if rt.login(saved[\"user\"], saved[\"password\"]) != 200",
        )
        for ln in lines:
            self.assertTrue(ln.startswith(allowed), f"password used outside the login step: {ln}")
        self.assertNotRegex(DRIVER.read_text(), r"console\.\w+\([^)]*password")


class LogCheck(unittest.TestCase):
    HEADER = "# uname -a: QNX qnxqemu 8.0.0 2026/06/05-16:26:03EDT x86pc x86_64\n# repo: abc\n"
    BODY = "PASS open-project (click_text; recorded, seg-01)\nPASS live-values (watch; recorded, seg-03)\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.admin = self.dir / "admin.json"
        self.admin.write_text(json.dumps({"user": "agent", "password": "Zq7-not-a-real-one"}))

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, text, *extra):
        log = self.dir / "editor-clip.log"
        log.write_text(text)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(OPENPLC_QNX_ADMIN_FILE=str(self.admin), EDITOR_STEPS=str(STEPS_FILE))
        return subprocess.run(["bash", str(SCRIPT), "--check", str(log), *extra], env=env, capture_output=True, text=True)

    def test_a_clip_file_must_match_the_final_sha(self):
        clip = self.dir / "editor.mp4"
        clip.write_bytes(b"clip")
        good = f"final: editor.mp4 length_s=45 sha256={hashlib.sha256(b'clip').hexdigest()}\n"
        self.assertEqual(self.check(self.HEADER + self.BODY + good, str(clip)).returncode, 0)
        r = self.check(self.HEADER + self.BODY + self.final(45), str(clip))
        self.assertEqual(r.returncode, 1)
        self.assertIn("not the clip on the final line", r.stdout)

    def final(self, secs):
        return f"final: editor.mp4 length_s={secs} sha256={'a' * 64}\n"

    def test_a_good_log_passes(self):
        r = self.check(self.HEADER + self.BODY + self.final(45))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_a_failed_step_is_refused(self):
        r = self.check(self.HEADER + self.BODY + "FAIL connect (click_button; recorded, seg-01; timeout)\n" + self.final(45))
        self.assertEqual(r.returncode, 1)
        self.assertIn("a step failed", r.stdout)

    def test_clip_length_outside_30_to_60_is_refused(self):
        for secs in (29, 61):
            r = self.check(self.HEADER + self.BODY + self.final(secs))
            self.assertEqual(r.returncode, 1, secs)
            self.assertIn("outside", r.stdout)

    def test_a_log_without_the_qnx_header_or_the_final_line_is_refused(self):
        self.assertEqual(self.check("# uname -a: Linux x\n" + self.BODY + self.final(45)).returncode, 1)
        self.assertEqual(self.check(self.HEADER + self.BODY).returncode, 1)

    def test_the_stored_password_or_a_password_line_is_refused(self):
        r = self.check(self.HEADER + self.BODY + "note Zq7-not-a-real-one\n" + self.final(45))
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Zq7-not-a-real-one", r.stdout + r.stderr)
        self.assertEqual(self.check(self.HEADER + self.BODY + "password: hunter2\n" + self.final(45)).returncode, 1)


if __name__ == "__main__":
    unittest.main()
