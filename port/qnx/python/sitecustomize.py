# SPDX-License-Identifier: GPL-3.0-only
"""Python start-up hook for the OpenPLC runtime on QNX (ADR 0054).

openplc-ctl puts this directory on PYTHONPATH when OPENPLC_PY_SELECTOR=poll, so every Python the
runtime starts (the REST server and the Python plugins inside plc_main) imports it first.

On QNX 8.0, epoll opened and closed from several threads at once leaves threads blocked for good
on the process's own epoll channel (results/qnx/epoll-threads.log). Werkzeug opens an epoll
selector at the end of every request, one request per thread, so the REST server hit this under
load: the blocked threads piled up until the VM ran out of memory (ADR 0054). poll() has no such problem. This makes poll the default selector; selectors.EpollSelector
and select.epoll stay available to code that asks for them by name.
"""
import sys


def use_poll(platform=sys.platform):
    """Make selectors.DefaultSelector the poll selector on QNX; True when it did."""
    if not platform.startswith("qnx"):
        return False
    import selectors

    if not hasattr(selectors, "PollSelector"):
        return False
    selectors.DefaultSelector = selectors.PollSelector
    return True


use_poll()
