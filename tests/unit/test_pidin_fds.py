"""scripts/pidin_fds.py: the REST server's epoll check reads pidin and fails closed (ADR 0054)."""
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
import pidin_fds  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "pidin_fds.py")

EPOLL = """     pid name
39596067 me/venvs/runtime/bin/python3
\t   0       1 r-        0 /dev/null
\t   4   81931 rw        0 UDS STREAM /data/var/run/runtime/log_runtime.socket
\t  14  39596067 <python3>:1
\t  15  39596067 <python3>:1
\t  16   81931 rw        0 I4TCP  127.0.0.1.8443       127.0.0.1.53572      CLOSE_WAIT
"""
POLL = """     pid name
39596067 me/venvs/runtime/bin/python3
\t   0       1 r-        0 /dev/null
\t  10   81931 rw        0 I4TCP  *.8443               *.*                  LISTEN
"""
OTHER = """     pid name
  4100 usr/bin/python3
\t   5    4100 <python3>:1
39596067 me/venvs/runtime/bin/python3
\t   0       1 r-        0 /dev/null
\t   6    4100 <python3>:1
"""


def run(text, pid):
    return subprocess.run([sys.executable, SCRIPT, str(pid)], input=text, capture_output=True,
                          text=True, check=False)


class SelfConnections(unittest.TestCase):
    def test_epoll_instances_counted(self):
        self.assertEqual(pidin_fds.self_connections(EPOLL, 39596067), 2)

    def test_poll_server_has_none(self):
        self.assertEqual(pidin_fds.self_connections(POLL, 39596067), 0)

    def test_connections_to_another_process_not_counted(self):
        self.assertEqual(pidin_fds.self_connections(OTHER, 39596067), 0)
        self.assertEqual(pidin_fds.self_connections(OTHER, 4100), 1)

    def test_empty_output_fails_closed(self):
        with self.assertRaises(pidin_fds.NoBlock):
            pidin_fds.self_connections("", 39596067)

    def test_header_only_fails_closed(self):
        with self.assertRaises(pidin_fds.NoBlock):
            pidin_fds.self_connections("     pid name\n", 39596067)

    def test_wrong_pid_fails_closed(self):
        with self.assertRaises(pidin_fds.NoBlock):
            pidin_fds.self_connections(POLL, 1234)

    def test_error_text_fails_closed(self):
        with self.assertRaises(pidin_fds.NoBlock):
            pidin_fds.self_connections("pidin: unable to access 39596067\n", 39596067)


class Cli(unittest.TestCase):
    def test_count_printed(self):
        r = run(EPOLL, 39596067)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "2"))

    def test_empty_exits_2_with_no_count(self):
        r = run("", 39596067)
        self.assertEqual((r.returncode, r.stdout), (2, ""))

    def test_bad_pid_argument(self):
        self.assertEqual(run(POLL, "x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
