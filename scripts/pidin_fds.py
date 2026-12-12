#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Count a QNX process's connections to itself in `pidin -p PID fds` output (ADR 0054).

An epoll instance shows in pidin as a connection of the process to its own pid, for example
`  14  39596067 <python3>:1` under the block of pid 39596067. The REST server runs with poll as
its selector, so the count must be 0.

    pidin -p PID fds | python3 scripts/pidin_fds.py PID

Prints the count and exits 0. Fails closed: exits 2 with a message on stderr when the output has
no block for PID (pidin failed, the process is gone, the output is empty), so a broken read can
never pass as "no epoll".
"""
import re
import sys

BLOCK = re.compile(r"^\s*(\d+)\s+\S")          # "39596067 me/venvs/runtime/bin/python3"
FD = re.compile(r"^\t\s*\d+\s+(\d+)\s+<[^>]*>")  # "    14  39596067 <python3>:1"


class NoBlock(ValueError):
    """The pidin output has no block for the pid."""


def self_connections(text, pid):
    """Return how many fds of PID's block connect to PID itself; NoBlock when there is no block."""
    pid = str(int(pid))
    inside = found = False
    count = 0
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("pid "):
            continue
        if not line.startswith("\t"):  # pidin indents fd lines with a tab, pids with spaces
            m = BLOCK.match(line)
            inside = bool(m) and m.group(1) == pid
            found = found or inside
            continue
        if inside:
            m = FD.match(line)
            if m and m.group(1) == pid:
                count += 1
    if not found:
        raise NoBlock("no pidin block for pid %s" % pid)
    return count


def main(argv):
    if len(argv) != 2 or not argv[1].isdigit():
        print("usage: pidin -p PID fds | pidin_fds.py PID", file=sys.stderr)
        return 2
    try:
        print(self_connections(sys.stdin.read(), argv[1]))
    except NoBlock as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
