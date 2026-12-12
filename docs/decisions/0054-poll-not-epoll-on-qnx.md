# ADR 0054: poll, not epoll, as the default selector for the runtime's Python on QNX

- Status: accepted
- Date: 2026-12-12
- Revises: ADR 0050 (the open signal 11 under the load test)

## Context

Under the load test of ADR 0050, the REST server's process sometimes died with signal 11, and
after such a run the lab VM ran out of memory (`fork: Not enough memory`). The cause was open.

## What the lab showed

All on the QSTI (QNX 8.0, x86_64), Python 3.14 of the runtime's venv. Counts only.

1. **Threads pile up after the hog.** A memory monitor during one run: the REST server had a few
   threads while the hog ran, then, once the hog ended, more than 600 within a few samples, and free
   memory fell to near zero. `pidin` on the server: 681 threads in state `SEND`, blocked on the
   server's own process, all on channel 1, which had a send queue of 681 and no thread receiving.
   The process held 680 sockets in `CLOSE_WAIT` (the clients had given up) and 682 connections to
   itself.
2. **Channel 1 is epoll.** A Python that only calls `select.epoll()` gets the same channel (same
   flags) and one extra thread in `RECEIVE`: QNX 8.0 serves epoll from a thread inside the process.
3. **Werkzeug opens an epoll per request.** Werkzeug 3.1.9 (`serving.py`, the end of `run_wsgi`)
   creates `selectors.DefaultSelector()` to drain the request socket, in the request's own thread.
   On QNX, Python's default selector is `EpollSelector`.
4. **The defect without OpenPLC.** `port/qnx/tests/epoll_threads.py`: threads that each open an
   epoll, register a socket and close it. `scripts/qnx-epoll-threads.sh` records it on the QSTI in
   `results/qnx/epoll-threads.log`: 6 of 6 runs that open and close an epoll in each of 8 threads
   ended with threads blocked; the 3 runs that keep one epoll per thread finished; 9 of 9 poll runs
   finished, the default selector with `port/qnx/python` included. No recorded run ended with a
   signal (`SIGSEGV 0, SIGABRT 0` in every case). The same script on Linux: every run finished.
   The same log holds the control for the load test's check: a Python holding one epoll shows one
   connection to itself in `pidin fds`, a Python holding a poll object shows none.
5. **The signal 11 in slm's log.** slm watches `on`, the root parent that waits for the non-root
   server (ADR 0035); the server is the process that ran the epoll code. The signal itself was seen
   only under the load test, after the blocked threads had run the VM out of memory (ADR 0050); the
   repro without OpenPLC shows the blocked threads, not a signal.

## Decision

- `port/qnx/python/sitecustomize.py` sets `selectors.DefaultSelector = selectors.PollSelector` when
  `sys.platform` starts with `qnx`. Code that asks for `select.epoll` or `EpollSelector` by name is
  left alone.
- `openplc-ctl run` puts `port/qnx/python` on `PYTHONPATH` when `OPENPLC_PY_SELECTOR=poll` (the
  default in `openplc-qnx.conf`; `default` keeps Python's own choice). The server and everything it
  starts inherit it, `plc_main` and its embedded Python plugins included.
- Crash reports for the next defect: `OPENPLC_FAULTHANDLER=yes` (default) exports
  `PYTHONFAULTHANDLER=1`, so a fatal signal writes every thread's Python stack to the log;
  `OPENPLC_CORE_LIMIT` sets the core file limit (default 0 as slm gives it, because a core file holds
  password hashes; raise it on a lab target only).
- `scripts/qnx-load-trace.sh` adds a check: the REST server holds no epoll instance (no connection
  of the process to itself in `pidin fds`). `scripts/pidin_fds.py` counts them and fails closed:
  pidin output with no block for the server's pid is a FAIL, never a count of 0.
- The fix sits in the port, not in an upstream patch: upstream runs on Linux, where epoll is fine.
  The defect belongs to QNX's epoll; reporting it to the QNX Python port is a separate step.

## Consequences

- With the fix, the load test of ADR 0050 passed 37 of 37 checks in 6 of 6 runs in a row on the lab VM, each with the fail-closed epoll check (`scripts/qnx-load-repeat.sh`, `results/qnx/beban-trace-ulang.log`, one line per run; `results/qnx/beban-trace.log` is the full log of one run): no thread blocked on the epoll channel, no signal in slm's log. Without the fix the crash came in 2 of 8 runs, so 6 clean runs make it unlikely but do not prove it gone; the epoll check names the cause directly in every run.
- A Python plugin that creates `select.epoll` by name still meets the defect. None of the runtime's
  plugins in v4.4.0 does.
- Selectors with very many file descriptors are slower with poll than with epoll. The runtime's
  server handles one socket per selector here.

## Undo

Set `OPENPLC_PY_SELECTOR=default` in `/etc/openplc-qnx.conf` and run `openplc-ctl reload`. To remove
it: drop `port/qnx/python/`, the `PYTHONPATH` lines in `openplc-ctl.sh`, the setting in the conf,
`tests/unit/test_py_selector.py`, the epoll check in `qnx-load-trace.sh`, and
`scripts/qnx-epoll-threads.sh` with its tool and log.
