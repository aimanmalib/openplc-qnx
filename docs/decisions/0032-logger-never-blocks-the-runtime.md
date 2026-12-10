# ADR 0032: The runtime's logger never blocks on a stalled connection (patch 0009)

- Status: accepted
- Date: 2026-12-11
- Resolves the open issue in ADR 0015, item 4

## Context

ADR 0015 recorded an open issue: after `kill -9` of the REST server, the supervisor restarts it
and it reattaches to the running PLC core, but the next program upload stays `TRANSITIONING` until
`openplc-ctl restart`. It happened in 3 of 3 runs on 1 Dec, and again on 10 Dec with the plain tank
program, so neither `/dev/openplc` nor the compile step is involved: a `STOP` then `START` through
the REST API, with no upload, stalls the same way.

What the target showed on 10 Dec, with the old core:

- `pidin` on the core: one thread holds a mutex and is `REPLY`-blocked on `io-sock`. The command
  socket thread and the watchdog wait on that mutex. The REST server's status calls time out.
- `netstat -f unix -a`: the killed server's end of the core's log connection
  (`log_runtime.socket`) is still there and still connected to the core. Its receive queue grows
  from 86 bytes one second after the kill to 8328 bytes, and stays there. `pidin fds` shows no
  process holding it. The new server's listener never sees the core: it accepts a fresh test
  client at once, but no core log line arrives after the kill.
- The core's logger (`core/src/plc_app/utils/log.c`) writes each line with a blocking `write()`
  while it holds `log_mutex`. Once that queue is full, the write never returns. Every thread that
  logs then stops: the start transition, the command socket, the watchdog.

Why `io-sock` keeps that end open is not known. Small tests with the same layout (a server that
starts its client with `Popen`, accepts it on a thread and is killed with `-9`) got `EPIPE` at
once, on QNX and on Linux, so I could not reduce it to a test case for a QNX report.

## Decision

Patch 0009 (`patches/0009-fix-log-never-block-the-runtime-on-a-stalled-log-con.patch`), guarded by
`__QNX__`, changes only how the logger sends:

- `send()` with `MSG_DONTWAIT | MSG_NOSIGNAL`, and a `poll()` for room of at most 250 ms
  (`LOG_SEND_WAIT_MS`) when the queue is full.
- If there is still no room, the send counts as failed. The existing code then closes the socket,
  keeps the line in its buffer, and the log thread reconnects to the current server within a
  second. Buffered lines go out after the reconnect.

On Linux `log_send()` is the old `write()`, so Linux builds behave as before. The fix is in the
core and not in the port's scripts because only the core can drop its own connection, and
restarting the core would undo the point of ADR 0013: the PLC outlives the web server.

## Evidence

- `tests/host/log-stall.sh` builds the patched `log.c` on the host with `-D__QNX__` against a log
  server that accepts and never reads, then logs 3,000 lines of about 1.5 KB. With patch 0009 all
  calls return and the logger reconnects. Run on `log.c` as patched up to 0008, the first full
  buffer blocks and the test fails on its alarm. The public CI runs it after the patches apply.
- `results/qnx/build-log-fix.log`: the installer on the target rebuilds `plc_main` with nine patches.
- `results/qnx/T3-after-kill.md` and `.log`: `AFTER_KILL=1 scripts/qnx-t3.sh` restarts the runtime,
  kills the REST server with `-9`, checks that the supervisor restarted it on the same `plc_main`,
  then runs T3 on that core: 21 of 21 steps, upload and compile included.

## Consequences

- README, the submission text, the deck and CHANGELOG no longer list the upload stall as a
  limitation.
- `results/qnx/tangki-devfs.log` (1 Dec) predates the fix and still shows the stall as an `INFO`
  line; it is kept as the record of that run. The counted check after a server kill is now
  `results/qnx/T3-after-kill.log`.
- Each server kill can leave one orphaned 8 KB buffer in `io-sock` until the core reconnects; the
  core no longer waits on it.
- Video version 3 names the eight patches that make the runtime build and run; 0009 came after it.

## Rollback

Delete `patches/0009-*`, `tests/host/` and the CI step that runs it; `install-qnx.sh` then resets
the target checkout to the tag and applies eight. Restore the limitation lines.
