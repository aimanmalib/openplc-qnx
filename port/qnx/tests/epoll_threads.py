# SPDX-License-Identifier: GPL-3.0-only
"""Several threads using a selector at once (scripts/qnx-epoll-threads.sh, ADR 0054).

Each thread has its own socket pair and loops LOOPS times over one case:
  epoll-open-close   select.epoll(): register the socket, close
  epoll-reuse        one select.epoll() per thread, registered once, polled every loop
  poll-open-close    selectors.PollSelector: register, select, close
  poll-reuse         one PollSelector per thread, selected every loop
  default-open-close selectors.DefaultSelector: register, select, close (what Werkzeug does at the
                     end of every request; sitecustomize.py of port/qnx/python makes it poll on QNX)
Prints one line of COUNTS: threads that finished and threads still running at the deadline. A crash
shows as the exit status. No times are written (QDL 4.6(i)). Python standard library only.
"""
import argparse
import select
import selectors
import socket
import threading
import time

CASES = ("epoll-open-close", "epoll-reuse", "poll-open-close", "poll-reuse", "default-open-close")


def one_case(case, sock, loops):
    kept = None
    for i in range(loops):
        if case == "epoll-open-close":
            ep = select.epoll()
            ep.register(sock.fileno(), select.EPOLLIN)
            ep.close()
        elif case == "epoll-reuse":
            if kept is None:
                kept = select.epoll()
                kept.register(sock.fileno(), select.EPOLLIN)
            kept.poll(0.001)
        elif case == "poll-reuse":
            if kept is None:
                kept = selectors.PollSelector()
                kept.register(sock, selectors.EVENT_READ)
            kept.select(0.001)
        else:
            cls = selectors.PollSelector if case == "poll-open-close" else selectors.DefaultSelector
            sel = cls()
            sel.register(sock, selectors.EVENT_READ)
            sel.select(0.001)
            sel.close()
    if kept is not None:
        kept.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("case", choices=CASES)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--loops", type=int, default=300)
    ap.add_argument("--wait", type=float, default=30.0, help="seconds to wait for the threads")
    a = ap.parse_args(argv)
    finished = []

    def worker():
        a_sock, b_sock = socket.socketpair()
        try:
            one_case(a.case, a_sock, a.loops)
            finished.append(1)
        finally:
            a_sock.close()
            b_sock.close()

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(a.threads)]
    for t in threads:
        t.start()
    end = time.monotonic() + a.wait
    for t in threads:
        t.join(max(0.0, end - time.monotonic()))
    stuck = sum(t.is_alive() for t in threads)
    print("%s: %d threads, %d finished, %d still running at the deadline"
          % (a.case, a.threads, len(finished), stuck), flush=True)
    return 1 if stuck else 0


if __name__ == "__main__":
    raise SystemExit(main())
