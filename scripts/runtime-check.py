#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Upload a program payload to an OpenPLC Runtime v4 and check that it reaches RUNNING (stdlib only).

  python3 scripts/runtime-check.py --url https://127.0.0.1:8443 --payload demo/tank/payload/program.zip --hold 60

Steps, through the runtime's own REST API: create the first admin on an empty runtime (a random
password, never printed; --admin-file keeps it for the next run), log in for a JWT, optionally
GET /api/ping (--ping), upload the payload as program.zip, wait for the
runtime's compile to finish, start the PLC, then read /api/status every --every seconds for
--hold seconds. Every step prints one timestamped line. Exit 0 only if every status read during
the hold says RUNNING. --watch skips the upload and start: it logs in and reads the status of the
program that is already running (the T4 soak, scripts/qnx-t4.sh).

The runtime serves a self-signed certificate on localhost; this script talks to a throwaway local
runtime, so it does not verify the certificate.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rtclient import Runtime, multipart, say, wait_until, zip_payload  # noqa: E402,F401  (re-exported for tests)


def run(args):
    rt = Runtime(args.url)
    body = wait_until(args.ready_timeout, 2, rt.version)
    if body is None:
        say(f"runtime did not answer /api/version within {args.ready_timeout} s")
        return 1
    say(f"runtime version: {json.dumps(body)}")
    status, caps = rt.call("GET", "capabilities")
    say(f"capabilities: HTTP {status} {json.dumps(caps)}")

    if args.admin_file:
        say(rt.admin(args.admin_file))
        if rt.token is None:
            return 1
    else:
        created, logged_in = rt.first_admin()
        say(f"create first admin: HTTP {created}")
        if rt.token is None:
            say(f"login failed: HTTP {logged_in}")
            return 1
    say("login: JWT received")

    if args.ping:
        # GET /api/ping goes through the REST server to the PLC core over its Unix socket.
        status, body = rt.call("GET", "ping")
        say(f"ping: HTTP {status} {json.dumps(body)}")
        if status != 200:
            return 1
    if args.watch:
        return hold(rt, args)
    if not args.payload:
        return 0

    archive = zip_payload(args.payload)
    status, body = rt.upload(archive)
    say(f"upload program.zip ({len(archive)} bytes): HTTP {status} {json.dumps(body)[:200]}")
    if status != 200:
        return 1

    body = rt.wait_compiled(args.compile_timeout)
    say(f"compilation: {body.get('status')} exit_code={body.get('exit_code')}")
    if body.get("status") != "SUCCESS":
        for line in (body.get("logs") or [])[-25:]:
            say(f"  compile log: {line}".rstrip())
        return 1

    status, body = rt.call("GET", "start-plc")
    say(f"start-plc: HTTP {status} {json.dumps(body)}")

    def running():
        _, body = rt.call("GET", "status")
        return body if isinstance(body, dict) and "RUNNING" in str(body.get("status")) else None

    body = wait_until(30, 1, running)
    if body is None:
        say("PLC did not reach RUNNING within 30 s")
        return 1
    say(f"status: {json.dumps(body)}")
    return hold(rt, args)


def hold(rt, args):
    """Read /api/status every --every seconds for --hold seconds; 0 only if every read says RUNNING."""
    start, ok, reads = time.monotonic(), True, 0
    while time.monotonic() - start < args.hold:
        time.sleep(args.every)
        code, body = rt.call("GET", "status")
        if code == 401 and getattr(args, "admin_file", None):
            # The runtime's JWT expires (Flask-JWT-Extended's default, 15 min): log in again.
            say(f"status: HTTP 401, {rt.admin(args.admin_file)}")
            code, body = rt.call("GET", "status")
        reads += 1
        state = body.get("status") if isinstance(body, dict) else body
        say(f"status after {time.monotonic() - start:5.1f} s: {state}")
        ok = ok and "RUNNING" in str(state)
    say(f"hold: {reads} status reads over {args.hold} s, all RUNNING: {'yes' if ok else 'no'}")
    return 0 if ok and (reads > 0 or not args.watch) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="runtime base URL, e.g. https://127.0.0.1:8443")
    parser.add_argument("--payload", help="program.zip, or a folder holding the Editor build output; "
                        "without it the check stops after login (and --ping)")
    parser.add_argument("--admin-file", help="JSON file (0600) with the lab admin's credentials: reuse them, "
                        "or create the first admin and store them there")
    parser.add_argument("--ping", action="store_true", help="GET /api/ping after login (REST server to PLC core)")
    parser.add_argument("--hold", type=float, default=60, help="seconds the PLC must stay RUNNING")
    parser.add_argument("--watch", action="store_true",
                        help="no upload or start: read the status of the running program for --hold seconds")
    parser.add_argument("--every", type=float, default=10, help="seconds between status reads")
    parser.add_argument("--ready-timeout", type=float, default=120)
    parser.add_argument("--compile-timeout", type=float, default=300)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
