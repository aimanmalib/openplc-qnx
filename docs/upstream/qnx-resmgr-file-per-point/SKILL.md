---
name: qnx-resmgr-file-per-point
description: "Covers a QNX resource manager that publishes many small values as one file each under a directory mount (for example I/O points, counters or settings as /dev/<name>/<group>/<n>), with the shutdown order that lets it start and stop many times inside a long-running host process. Read this when writing or debugging such a resource manager: open of a path you attached fails with `ENOENT` from the same process, root can write a file that should be read-only, `pread()` on the device fails with `ENOSYS`, a client holding a descriptor across a stop, or a service thread that has to be stopped and joined from another thread."
---

# Resource manager with one file per point

This skill is about one shape of QNX resource manager: a single directory mount, and under it a fixed
set of small text files, one per value. A shell, Python or C client reads and writes them with plain
`open`/`read`/`write`, with no library and no message protocol of its own. It is a good fit for I/O
points, status words and settings that other processes on the same machine want to see.

Scope proved: QNX 8.0.0 x86_64, the quick-start target image in QEMU, December 2026. The resource
manager ran inside a host process that loads it as a plugin with `dlopen()` and starts and stops it
many times. Nothing here was checked on aarch64 or on hardware.

## Layout and open

Attach the mount point once, as a directory, and resolve the rest of the path yourself in `io_open`:

```c
g.rid = resmgr_attach(dpp, &rattr, "/dev/example", _FTYPE_ANY, _RESMGR_FLAG_DIR,
                      &connect_funcs, &io_funcs, &dir_attr);
```

- With `_RESMGR_FLAG_DIR`, `io_open` receives the part of the path below the mount point in
  `msg->connect.path` (empty for the mount point itself). Look it up in a fixed table built at start
  (one `iofunc_attr_t` per node, each with its own inode) and pass that node's attribute to
  `iofunc_open_default()`. An unknown path returns `ENOENT`.
- One attach for the directory is cheaper to start and stop than one attach per file, and the node
  table is the single place that decides which files exist.

## Read-only points: refuse in io_open

Mode bits do not stop root, and clients of a system service often run as root. A point that must not
be written (an output, a status file, the directory) is refused in `io_open` before
`iofunc_open_default()`:

```c
if ((msg->connect.ioflag & _IO_FLAG_WR) && !node_is_writable(node))
    return EACCES;
```

Proved by writing to an output file and to `status` as root: the shell reports `Permission denied`.
Keep the mode bits as well (for example `0660`, owner root) so a non-root login user cannot
read the points at all.

Validate written text in `io_write` and return `EINVAL` for a value out of range. Proved: `2` written
to a bit file and `65536` written to a 16-bit word file both fail with `EINVAL`.

## The process that attaches cannot open its own paths

Without `_RESMGR_FLAG_SELF`, the process that attached `/dev/example` gets `ENOENT` when it opens a
path under it. A self-test inside the same process therefore fails for a reason that has nothing to
do with the resource manager. Open the files from a child process (`fork()` then `open()`), or attach
with `_RESMGR_FLAG_SELF` if the process really needs its own files.

```sh
ls /dev/example && cat /dev/example/status   # from another shell: expect the files and a value
```

## Channel and service thread

Create the channel yourself, so its flags and the service thread's priority are explicit:

```c
chid = ChannelCreate(_NTO_CHF_DISCONNECT | _NTO_CHF_UNBLOCK | _NTO_CHF_FIXED_PRIORITY);
dpp  = dispatch_create_channel(chid, 0);
```

- `_NTO_CHF_FIXED_PRIORITY` turns off priority inheritance from the client, so the service thread
  stays at the priority you give it (here `SCHED_RR` at a configured value) even when a
  higher-priority client sends to it. Use it when the time-critical threads of the host process
  must stay above the service thread. The flag name and value come from the target's
  `sys/neutrino.h`. What it changes was checked on QNX 8.0 with a small test program (two
  channels in one process, one with the flag): without the flag, a client at a higher or a lower
  priority moves the receiving thread to the client's priority; with it, the thread stays at its
  own. A low-priority client on a plain channel would drop the service thread below a busy
  process, so the flag matters in both directions.
- Run the dispatch loop (`dispatch_block()` / `dispatch_handler()`) in one thread created with
  `PTHREAD_EXPLICIT_SCHED`, so the priority is not inherited from whoever called start.

```sh
grep -n _NTO_CHF_FIXED_PRIORITY "$QNX_TARGET"/usr/include/sys/neutrino.h   # expect one define
```

## Stopping: a pulse, a join, then release in reverse

A blocked dispatch loop does not see a flag. Wake it with a pulse on a side-channel connection to
its own channel:

```c
pulse = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, on_stop_pulse, NULL);
coid  = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
/* stop, from another thread: */
atomic_store(&stop, true);
MsgSendPulse(coid, -1, pulse, 0);
pthread_join(thread, NULL);
```

After the join, release in this order: `dispatch_context_free()`,
`resmgr_detach(dpp, rid, _RESMGR_DETACH_ALL)`, `pulse_detach()`, `ConnectDetach()`,
`dispatch_destroy()`, `ChannelDestroy()`. Release the same way on every failure path of start, so a
failed start leaves nothing attached.

Proved with 25 load, start, stop and unload pairs in one process while a child held `status` and an
input file open, idle on even pairs and reading in a loop on odd pairs. Every stop returned. After the
stop, each read or write on a held descriptor failed with `EBADF` and nothing hung.
`_RESMGR_DETACH_ALL` plus destroying the channel was enough; no per-client cleanup was needed.

If the host process unloads the code with `dlclose()`, join the service thread first: `dlclose()`
really unmaps the object on QNX.

## `pread()` gets `ENOSYS` unless `io_read` handles offsets

An `io_read` that only accepts `_IO_XTYPE_NONE` answers `pread()` with `ENOSYS`. Shell `read`, `cat`,
and Python `read_text()` use plain reads and work. A C test that polls a file should use
`lseek(fd, 0, SEEK_SET)` and `read()`, or the handler must also accept `_IO_XTYPE_OFFSET`.

## Tests worth keeping

- Functional: every file exists, every input round-trips, every error case returns the expected
  `errno` (`ENOENT`, `EACCES`, `EINVAL`), and a non-root user is refused.
- Lifecycle: the 25-pair start/stop run above, with an alarm signal that turns a hang into a failure.
- Concurrency: two processes, 1,000 write/read cycles each, on different input files at the same time,
  each checking it reads back what it wrote.
