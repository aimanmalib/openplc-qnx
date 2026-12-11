# SPDX-License-Identifier: GPL-3.0-only
"""Wait for a /dev/openplc file to change (io_notify, ADR 0043). Stdlib only.

The qnx_resmgr device reports a file as readable only when its value changed since this open file
last read it, so select() blocks until the PLC switches the pump or raises the alarm. Plain files
(tests, a copy of the tree) are always readable; the probe at start sees that and the waiter falls
back to a plain sleep, which is how the advisor worked before. min_gap_s keeps a flapping output
from starting looks (and model calls) back to back: a wake comes no sooner than min_gap_s after the
previous mark().
Educational prototype, not for controlling real machinery.
"""
import os
import select
import time


class ChangeWait:
    def __init__(self, paths, min_gap_s=0, select_fn=select.select, sleep=time.sleep, clock=time.monotonic):
        self._select = select_fn
        self._sleep = sleep
        self._clock = clock
        self.min_gap_s = min_gap_s
        self._marked = clock()
        self.fds = []
        try:
            for p in paths:
                self.fds.append(os.open(p, os.O_RDONLY))
        except OSError:
            self.close()
        self.notify = bool(self.fds) and self._probe()

    def _probe(self):
        """True when the files are not readable right after a read: the device supports io_notify."""
        try:
            self._read_all()
            ready, _, _ = self._select(self.fds, [], [], 0)
        except (OSError, ValueError):
            return False
        return not ready

    def _read_all(self):
        for fd in self.fds:
            os.lseek(fd, 0, os.SEEK_SET)
            os.read(fd, 64)

    def mark(self):
        """Call before each look: what is read now is not a change any more, so a change after this
        point (even during the look) ends the next wait at once."""
        self._marked = self._clock()
        if self.notify:
            try:
                self._read_all()
            except OSError:
                self.notify = False
                self.close()

    def wait(self, timeout_s):
        """True when a watched file changed before timeout_s, False after a plain timeout or sleep."""
        if self.notify:
            try:
                ready, _, _ = self._select(self.fds, [], [], timeout_s)
                if ready:
                    rest = self.min_gap_s - (self._clock() - self._marked)
                    if rest > 0:
                        self._sleep(rest)
                return bool(ready)
            except (OSError, ValueError):
                self.notify = False
                self.close()
        self._sleep(timeout_s)
        return False

    def close(self):
        for fd in self.fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self.fds = []
