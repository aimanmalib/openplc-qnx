#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Upload a program payload to an OpenPLC Runtime v4 and check that it reaches RUNNING (stdlib only).

  python3 scripts/runtime-check.py --url https://127.0.0.1:8443 --payload demo/tank/payload/program.zip --hold 60

Steps, through the runtime's own REST API: create the first admin on an empty runtime (a random
password, never printed), log in for a JWT, upload the payload as program.zip, wait for the
runtime's compile to finish, start the PLC, then read /api/status every --every seconds for
--hold seconds. Every step prints one timestamped line. Exit 0 only if every status read during
the hold says RUNNING.

The runtime serves a self-signed certificate on localhost; this script talks to a throwaway local
runtime, so it does not verify the certificate.
"""
import argparse
import io
import json
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def stamp():
    return datetime.now(timezone.utc).strftime("%H:%M:%SZ")


def say(text):
    print(f"[{stamp()}] {text}", flush=True)


class Runtime:
    def __init__(self, url, timeout=30):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.token = None
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE

    def call(self, method, path, body=None, content_type=None):
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None and content_type is None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        elif body is not None:
            data, headers["Content-Type"] = body, content_type
        req = urllib.request.Request(f"{self.url}/api/{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self.ctx) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as err:
            raw = err.read()
            try:
                return err.code, json.loads(raw or b"null")
            except ValueError:
                return err.code, raw.decode(errors="replace")[:200]


def zip_payload(path):
    """program.zip bytes: the file itself, or a build output folder zipped at its root."""
    if Path(path).is_file():
        return Path(path).read_bytes()
    folder = path
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(Path(folder).rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(folder).as_posix())
    return buf.getvalue()


def multipart(field, filename, content):
    boundary = "----openplc-qnx-" + secrets.token_hex(8)
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            "Content-Type: application/zip\r\n\r\n").encode()
    return head + content + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def wait_until(deadline_s, every_s, probe):
    end = time.monotonic() + deadline_s
    while True:
        result = probe()
        if result is not None or time.monotonic() >= end:
            return result
        time.sleep(every_s)


def run(args):
    rt = Runtime(args.url)

    def version():
        try:
            status, body = rt.call("GET", "version")
            return body if status == 200 else None
        except (urllib.error.URLError, OSError):
            return None

    body = wait_until(args.ready_timeout, 2, version)
    if body is None:
        say(f"runtime did not answer /api/version within {args.ready_timeout} s")
        return 1
    say(f"runtime version: {json.dumps(body)}")
    status, caps = rt.call("GET", "capabilities")
    say(f"capabilities: HTTP {status} {json.dumps(caps)}")

    user, password = "agent", secrets.token_urlsafe(18)
    status, body = rt.call("POST", "create-user", {"username": user, "password": password})
    say(f"create first admin: HTTP {status}")
    status, body = rt.call("POST", "login", {"username": user, "password": password})
    if status != 200 or not isinstance(body, dict) or "access_token" not in body:
        say(f"login failed: HTTP {status}")
        return 1
    rt.token = body["access_token"]
    say("login: HTTP 200, JWT received")

    archive = zip_payload(args.payload)
    form, ctype = multipart("file", "program.zip", archive)
    status, body = rt.call("POST", "upload-file", form, ctype)
    say(f"upload program.zip ({len(archive)} bytes): HTTP {status} {json.dumps(body)[:200]}")
    if status != 200:
        return 1

    last = {}

    def compiled():
        _, body = rt.call("GET", "compilation-status")
        last.update(body if isinstance(body, dict) else {})
        return body if isinstance(body, dict) and body.get("status") in ("SUCCESS", "FAILED") else None

    body = wait_until(args.compile_timeout, 3, compiled) or last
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
    start, ok, reads = time.monotonic(), True, 0
    while time.monotonic() - start < args.hold:
        time.sleep(args.every)
        _, body = rt.call("GET", "status")
        reads += 1
        state = body.get("status") if isinstance(body, dict) else body
        say(f"status after {time.monotonic() - start:5.1f} s: {state}")
        ok = ok and "RUNNING" in str(state)
    say(f"hold: {reads} status reads over {args.hold} s, all RUNNING: {'yes' if ok else 'no'}")
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="runtime base URL, e.g. https://127.0.0.1:8443")
    parser.add_argument("--payload", required=True, help="program.zip, or a folder holding the Editor build output")
    parser.add_argument("--hold", type=float, default=60, help="seconds the PLC must stay RUNNING")
    parser.add_argument("--every", type=float, default=10, help="seconds between status reads")
    parser.add_argument("--ready-timeout", type=float, default=120)
    parser.add_argument("--compile-timeout", type=float, default=300)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
