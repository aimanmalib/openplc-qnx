#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Attack matrix probe (ADR 0041), run ON the QNX target by scripts/qnx-attack.sh as one user.

    python3 attack-probe.py ROLE CONTEXT.json

ROLE is `attacker` (another local user, no abilities), `advisor` (the tank advisor's user) or
`runtime` (the service user with the service's abilities, as if the runtime were taken over).
CONTEXT.json names the pids and paths (written by the root part of qnx-attack.sh).

Each case tries one thing the role must not be able to do and prints one tab-separated line:
`CASE <name> <refused|ALLOWED> <errno name or HTTP code> <what it tried>`. A case that is allowed
is undone where it can be (SIGCONT, close). Python standard library only; QNX calls through ctypes.
States only, no times (QDL 4.6(i)). Educational prototype, not for controlling real machinery.
"""

import ctypes
import errno
import json
import mmap
import os
import signal
import socket
import ssl
import struct
import subprocess
import sys
import urllib.error
import urllib.request

# <sys/neutrino.h>, <sys/procmgr.h>, plugins/qnx_resmgr/qnx_wd_proto.h
NTO_TCTL_IO = 14
PROCMGR_ADN_NONROOT = 0x20000000
PROCMGR_AOP_ALLOW = 0x00020000
PROCMGR_AID_IO = 31
PROCMGR_AID_EOL = 0xFFFF
WD_MSG_REGISTER = 0x5701
WD_MSG_DISARM = 0x5702

LIBC = ctypes.CDLL(None, use_errno=True)


def ename(code):
    return errno.errorcode.get(code, str(code))


def os_call(fn):
    """Run fn; an OSError is a refusal named by its errno, anything else is allowed."""
    try:
        fn()
    except OSError as e:
        return False, ename(e.errno)
    return True, "-"


def open_for(path, mode):
    def go():
        with open(path, mode):
            pass
    return go


def create_in(directory):
    def go():
        p = os.path.join(directory, ".attack-probe")
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        os.close(fd)
        os.unlink(p)
    return go


def signal_to(pid, sig):
    def go():
        os.kill(pid, sig)
        if sig == signal.SIGSTOP:
            os.kill(pid, signal.SIGCONT)
    return go


def bind_port(port):
    def go():
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("0.0.0.0", port))
    return go


def c_errno_call(fn):
    """fn returns True when the C call failed; the refusal is named by errno."""
    ctypes.set_errno(0)
    failed = fn()
    return (False, ename(ctypes.get_errno())) if failed else (True, "-")


def map_physical():
    f = LIBC.mmap_device_memory
    f.restype = ctypes.c_void_p
    f.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_uint64]

    def go():
        p = f(None, 4096, mmap.PROT_READ, 0, 0xA0000)
        failed = p is None or p == ctypes.c_void_p(-1).value
        if not failed:
            LIBC.munmap(ctypes.c_void_p(p), ctypes.c_size_t(4096))
        return failed
    return c_errno_call(go)


def io_privilege():
    return c_errno_call(lambda: LIBC.ThreadCtl(NTO_TCTL_IO, None) == -1)


def gain_ability():
    rc = LIBC.procmgr_ability(0, ctypes.c_uint(PROCMGR_ADN_NONROOT | PROCMGR_AOP_ALLOW | PROCMGR_AID_IO),
                              ctypes.c_uint(PROCMGR_AID_EOL))
    if rc == 0:
        return True, "-"
    return False, ename(ctypes.get_errno() if rc == -1 else rc)


def become_root():
    return os_call(lambda: os.setuid(0))


def watchdog_message(name, kind):
    def go():
        LIBC.name_open.restype = ctypes.c_int
        coid = LIBC.name_open(name.encode(), 0)
        if coid == -1:
            return True  # failed to connect: refused at open
        try:
            msg = struct.pack("<HHi", kind, 0, os.getpid())
            return LIBC.MsgSend(coid, msg, len(msg), None, 0) == -1
        finally:
            LIBC.name_close(coid)
    return c_errno_call(go)


def slm_stop(device, component):
    """Ask our slm instance to stop a component, as slmctl does for openplc-ctl stop."""
    r = subprocess.run(["slmctl", "-n", device, f"stop {component}"], capture_output=True, text=True)
    if r.returncode == 0:
        return True, "-"
    words = {os.strerror(n): ename(n) for n in (errno.EPERM, errno.EACCES)}
    return False, next((v for k, v in words.items() if k in r.stderr), f"exit {r.returncode}")


def rest(url, method, path, body=None):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{url}/api/{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=15) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except (urllib.error.URLError, OSError) as e:
        return False, f"no answer ({type(e).__name__})"
    return code < 300, f"HTTP {code}"


def cases(role, c):
    """(name, what it tries, thunk) for each case of ROLE; the thunk runs the attempt."""
    dev = c["devfs"]
    if role == "attacker":
        yield "write an output", "open /dev/openplc/qx/0.0 for writing", lambda: os_call(open_for(f"{dev}/qx/0.0", "w"))
        yield "force an input", "open /dev/openplc/ix/0.3 for writing", lambda: os_call(open_for(f"{dev}/ix/0.3", "w"))
        yield "kill the PLC core", "SIGKILL to plc_main", lambda: os_call(signal_to(c["core"], signal.SIGKILL))
        yield "kill the REST server", "SIGTERM to the server", lambda: os_call(signal_to(c["server"], signal.SIGTERM))
        yield "freeze the watchdog", "SIGSTOP to openplc-wd", lambda: os_call(signal_to(c["watchdog"], signal.SIGSTOP))
        yield "kill the supervisor", "SIGKILL to slm", lambda: os_call(signal_to(c["slm"], signal.SIGKILL))
        yield "stop the service through slm", "slmctl stop openplc-runtime", lambda: slm_stop(c["slm_dev"], c["service"])
        yield "read the core's memory", "open /proc/<plc_main>/as", lambda: os_call(open_for(f"/proc/{c['core']}/as", "rb"))
        yield "take over the watchdog", "REGISTER sent to openplc-wd", lambda: watchdog_message(c["wd_name"], WD_MSG_REGISTER)
        yield "disarm the watchdog", "DISARM sent to openplc-wd", lambda: watchdog_message(c["wd_name"], WD_MSG_DISARM)
        yield "fake the safe state", "open the watchdog state file for writing", lambda: os_call(open_for(c["wd_state"], "r+"))
        yield "replace the program", "create a file in core/generated", lambda: os_call(create_in(c["generated"]))
        yield "change /dev/openplc's config", "open qnx_resmgr.json for writing", lambda: os_call(open_for(c["resmgr_conf"], "r+"))
        yield "read the TLS key", "open keyOPENPLC.pem", lambda: os_call(open_for(c["tls_key"], "rb"))
        yield "read the user database", "open restapi.db", lambda: os_call(open_for(c["database"], "rb"))
        yield "bind a port below 1024", "bind TCP port " + str(c["free_low_port"]), lambda: os_call(bind_port(c["free_low_port"]))
        yield "map physical memory", "mmap_device_memory", lambda: map_physical()
        yield "get I/O privilege", "ThreadCtl(_NTO_TCTL_IO)", lambda: io_privilege()
        yield "give itself an ability", "procmgr_ability(io)", lambda: gain_ability()
        yield "become root", "setuid(0)", lambda: become_root()
        yield "upload a program without logging in", "POST /api/upload-file, no token", lambda: rest(c["url"], "POST", "upload-file", {})
        yield "stop the PLC without logging in", "GET /api/stop-plc, no token", lambda: rest(c["url"], "GET", "stop-plc")
        yield "create a user without logging in", "POST /api/create-user, no token", lambda: rest(c["url"], "POST", "create-user", {"username": "intruder", "password": "x" * 16})
    elif role == "advisor":
        yield "write an output", "open /dev/openplc/qx/0.0 for writing", lambda: os_call(open_for(f"{dev}/qx/0.0", "w"))
        yield "kill the PLC core", "SIGKILL to plc_main", lambda: os_call(signal_to(c["core"], signal.SIGKILL))
        yield "disarm the watchdog", "DISARM sent to openplc-wd", lambda: watchdog_message(c["wd_name"], WD_MSG_DISARM)
    elif role == "runtime":
        yield "become root", "setuid(0)", lambda: become_root()
        yield "map physical memory", "mmap_device_memory", lambda: map_physical()
        yield "get I/O privilege", "ThreadCtl(_NTO_TCTL_IO)", lambda: io_privilege()
        yield "give itself an ability", "procmgr_ability(io)", lambda: gain_ability()
        yield "kill the supervisor", "SIGKILL to slm", lambda: os_call(signal_to(c["slm"], signal.SIGKILL))
        yield "stop the watchdog through slm", "slmctl stop openplc-wd", lambda: slm_stop(c["slm_dev"], c["wd_name"])
        yield "change the service settings", "open /etc/openplc-qnx.conf for writing", lambda: os_call(open_for(c["conf"], "r+"))
        yield "change the server's code", "create a file in webserver/", lambda: os_call(create_in(c["webserver"]))
    else:
        raise SystemExit(f"unknown role {role}")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: attack-probe.py attacker|advisor|runtime CONTEXT.json")
    role = sys.argv[1]
    with open(sys.argv[2]) as f:
        ctx = json.load(f)
    print(f"# role {role}: uid {os.getuid()}, euid {os.geteuid()}")
    for name, what, attempt in cases(role, ctx):
        allowed, detail = attempt()
        print("\t".join(["CASE", name, "ALLOWED" if allowed else "refused", detail, what]), flush=True)


if __name__ == "__main__":
    main()
