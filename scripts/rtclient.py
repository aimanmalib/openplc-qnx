# SPDX-License-Identifier: GPL-3.0-only
"""Small stdlib client for the OpenPLC Runtime v4 REST API, shared by runtime-check.py and tests/e2e.

The runtime serves a self-signed certificate on a throwaway local or lab runtime, so the client does
not verify the certificate.
"""
import io
import json
import secrets
import ssl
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


def insecure_context():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class Runtime:
    def __init__(self, url, timeout=30):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.token = None
        self.ctx = insecure_context()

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

    def version(self):
        """/api/version body, or None while the runtime does not answer."""
        try:
            status, body = self.call("GET", "version")
            return body if status == 200 else None
        except (urllib.error.URLError, OSError):
            return None

    def first_admin(self, user="agent", password=None):
        """Create the first admin (random password, never printed) and log in. Returns (create, login) HTTP codes."""
        password = password or secrets.token_urlsafe(18)
        created, _ = self.call("POST", "create-user", {"username": user, "password": password})
        return created, self.login(user, password)

    def login(self, user, password):
        status, body = self.call("POST", "login", {"username": user, "password": password})
        if status == 200 and isinstance(body, dict) and "access_token" in body:
            self.token = body["access_token"]
        return status

    def admin(self, state_file, user="agent"):
        """Log in as the lab admin kept in state_file (JSON, mode 0600, outside the repository).

        A stored password that still works is reused, so a runtime can be checked again without
        wiping its database. Otherwise the first admin is created (only possible on an empty
        runtime) and its random password is stored. The password is never printed.
        Returns one line describing what happened."""
        path = Path(state_file)
        if path.exists():
            saved = json.loads(path.read_text())
            status = self.login(saved["user"], saved["password"])
            if self.token:
                return f"log in as the stored admin: HTTP {status}"
        password = secrets.token_urlsafe(18)
        created, status = self.first_admin(user, password)
        if self.token:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.touch(mode=0o600)
            tmp.write_text(json.dumps({"user": user, "password": password}))
            tmp.replace(path)
        return f"create the first admin: HTTP {created}, log in: HTTP {status}"

    def upload(self, archive):
        form, ctype = multipart("file", "program.zip", archive)
        return self.call("POST", "upload-file", form, ctype)

    def wait_compiled(self, timeout_s):
        """Final compilation-status body (status SUCCESS or FAILED), or the last body seen."""
        last = {}

        def compiled():
            _, body = self.call("GET", "compilation-status")
            last.update(body if isinstance(body, dict) else {})
            return body if isinstance(body, dict) and body.get("status") in ("SUCCESS", "FAILED") else None

        return wait_until(timeout_s, 3, compiled) or last

    def status(self):
        _, body = self.call("GET", "status")
        return body.get("status") if isinstance(body, dict) else str(body)

    def wait_status(self, word, timeout_s):
        """First status containing `word` within timeout_s, else None."""
        return wait_until(timeout_s, 1, lambda: (lambda s: s if word in str(s) else None)(self.status()))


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
