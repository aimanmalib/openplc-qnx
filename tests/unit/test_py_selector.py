# SPDX-License-Identifier: GPL-3.0-only
"""ADR 0054: poll as the default selector for every Python the runtime starts on QNX.

Nothing here reaches the QNX target; scripts/qnx-epoll-threads.sh runs the same tool there.
"""
import importlib.util
import os
import re
import selectors
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHIM = REPO / "port" / "qnx" / "python" / "sitecustomize.py"
TOOL = REPO / "port" / "qnx" / "tests" / "epoll_threads.py"
CONF = REPO / "port" / "qnx" / "openplc-qnx.conf"
CTL = REPO / "port" / "qnx" / "openplc-ctl.sh"


def load_shim():
    spec = importlib.util.spec_from_file_location("openplc_qnx_sitecustomize", SHIM)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def conf_value(name):
    m = re.search(r"^%s=(\S*)$" % name, CONF.read_text(), re.M)
    return m.group(1) if m else None


class ShimTest(unittest.TestCase):
    def setUp(self):
        self.saved = selectors.DefaultSelector

    def tearDown(self):
        selectors.DefaultSelector = self.saved

    def test_qnx_gets_poll(self):
        shim = load_shim()
        self.assertTrue(shim.use_poll("qnx8"))
        self.assertIs(selectors.DefaultSelector, selectors.PollSelector)

    def test_other_platforms_keep_their_selector(self):
        shim = load_shim()  # runs use_poll() for this host's platform on import
        for platform in ("linux", "darwin", "win32"):
            self.assertFalse(shim.use_poll(platform))
        if not sys.platform.startswith("qnx"):
            self.assertIs(selectors.DefaultSelector, self.saved)

    def test_named_epoll_is_left_alone(self):
        load_shim().use_poll("qnx8")
        if hasattr(selectors, "EpollSelector"):
            self.assertIsNot(selectors.EpollSelector, selectors.PollSelector)


class WiringTest(unittest.TestCase):
    def test_conf_default_is_poll(self):
        self.assertEqual(conf_value("OPENPLC_PY_SELECTOR"), "poll")

    def test_ctl_puts_the_shim_on_pythonpath(self):
        text = CTL.read_text()
        self.assertIn('PYTHONPATH="$OPENPLC_PORT_DIR/port/qnx/python', text)
        self.assertIn("export PYTHONPATH", text)
        # The shim directory in the ctl is where the file is in the repository.
        self.assertTrue((REPO / "port" / "qnx" / "python" / "sitecustomize.py").is_file())

    def test_core_files_off_by_default(self):
        self.assertEqual(conf_value("OPENPLC_CORE_LIMIT"), "0")
        self.assertEqual(conf_value("OPENPLC_FAULTHANDLER"), "yes")

    def test_ctl_shell_parses(self):
        subprocess.run(["bash", "-n", str(CTL)], check=True)


class ToolTest(unittest.TestCase):
    def run_tool(self, *args, extra_env=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        e.update(extra_env or {})
        return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True,
                              env=e, timeout=60)

    def test_every_case_finishes_on_this_host(self):
        cases = ["poll-open-close", "poll-reuse", "default-open-close"]
        if hasattr(selectors, "EpollSelector"):
            cases += ["epoll-open-close", "epoll-reuse"]
        for case in cases:
            r = self.run_tool(case, "--threads", "4", "--loops", "20", "--wait", "20")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("%s: 4 threads, 4 finished, 0 still running" % case, r.stdout)

    def test_output_has_no_times(self):
        r = self.run_tool("poll-reuse", "--threads", "2", "--loops", "5")
        self.assertNotRegex(r.stdout, r"\d+(\.\d+)?\s*(ms|us|µs|s)\b")

    def test_shim_on_pythonpath_is_imported(self):
        e = {"PYTHONPATH": str(SHIM.parent)}
        code = "import sys; print(getattr(sys.modules.get('sitecustomize'), '__file__', ''))"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}, **e})
        self.assertEqual(Path(r.stdout.strip()).resolve(), SHIM.resolve(), r.stderr)


if __name__ == "__main__":
    unittest.main()
