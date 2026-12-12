#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tank demo web page (stdlib only). Educational prototype, not for controlling real machinery.

One page, no outside assets: page.html with the text from teks.json and the marks from program.json.
  GET  /           the page
  GET  /hmi3d.js, /hmi3d-state.js, /vendor/three-hmi.min.js   the 3D view (ADR 0049); nothing else is served from disk
  GET  /api/tank   {"level", "stop", "pump", "alarm", "runtime", "advisor", "watchdog"}; null where a source does not answer
                   ("advisor" = the latest look of demo/advisor/advisor.py from tank.toml [advisor].state_file)
  POST /api/stop   {"on": true|false} sets the stop input (simulated, %IX0.3)
Settings: tank.toml [web]. Runtime status: /dev/openplc/status (devfs) or the REST API, logging in with
OPENPLC_USER / OPENPLC_PASSWORD from the environment (without them the status shows "no answer").
"""
import argparse
import json
import os
import ssl
import threading
import time
import urllib.error
from pathlib import Path
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import tankio

HERE = tankio.HERE


def page_config(settings):
    program = json.loads((HERE / "program.json").read_text())
    marks = {k: v["value"] for k, v in program["thresholds"].items()}
    web, adv, hmi = settings["web"], settings["advisor"], settings["hmi"]
    return {"poll_ms": web["poll_ms"], "default_lang": web["default_lang"],
            "trend_s": hmi["trend_s"], "alarms": [{"key": a["key"], "priority": a["priority"]} for a in hmi["alarms"]],
            "max_level": settings["plant"]["max_level"],
            "advisor": {"check": adv["check_keys"], "alarm": adv["alarm_keys"]}, "hmi3d": settings["hmi3d"],
            "marks": {"low": marks["LOW_LEVEL"], "high": marks["HIGH_LEVEL"], "alarm": marks["ALARM_LEVEL"]}}


def render_page(settings):
    teks = {k: v for k, v in json.loads((HERE / "teks.json").read_text()).items() if not k.startswith("_")}
    html = (HERE / "page.html").read_text()
    return (html.replace("/*TEKS*/null", _script_json(teks))
                .replace("/*CONFIG*/null", _script_json(page_config(settings))))


# The only files served from disk besides the page: a fixed list, never a path taken from the request.
STATIC = {"/hmi3d.js": "hmi3d.js", "/hmi3d-state.js": "hmi3d-state.js",
          "/vendor/three-hmi.min.js": "vendor/three-hmi.min.js"}


def _script_json(value):
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


class RuntimeStatus:
    """Latest /api/status word from the REST API, refreshed in a background thread."""

    def __init__(self, url, user, password, every_s):
        self.url, self.user, self.password, self.every_s = url.rstrip("/"), user, password, every_s
        self.token, self.value = None, None
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname, self.ctx.verify_mode = False, ssl.CERT_NONE  # runtime's self-signed cert

    def _call(self, method, path, body=None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        req = urllib.request.Request(f"{self.url}/api/{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5, context=self.ctx) as resp:
            return json.loads(resp.read() or b"null")

    def poll_once(self):
        if not (self.user and self.password):
            return None
        try:
            if not self.token:
                self.token = self._call("POST", "login", {"username": self.user, "password": self.password})["access_token"]
            body = self._call("GET", "status")
            word = body.get("status") if isinstance(body, dict) else None
            self.value = str(word).rsplit(":", 1)[-1] if word else None  # the API answers "STATUS:RUNNING"
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
            self.token, self.value = None, None
        return self.value

    def loop(self):
        while True:
            self.poll_once()
            time.sleep(self.every_s)


ADVISOR_TEXT_MAX = 600  # characters per sentence shown; a longer model answer is cut


def advisor_state(conf, now=None):
    """{"key", "age_s", "text": {lang: sentence}, "source": {lang: "rule"|"model"}} from the advisor's state file
    (age_s = whole seconds since that look, shown on the page so an older look is not read as live),
    or None when there is no file, it does not parse, or its look is older than conf["stale_s"]."""
    if not conf.get("state_file"):
        return None
    try:
        rec = json.loads(Path(conf["state_file"]).read_text(encoding="utf-8"))
        age = (time.time() if now is None else now) - float(rec["at"])
        text, source = rec["text"], rec.get("source") or {}
        if abs(age) > conf["stale_s"] or not isinstance(text, dict) or not isinstance(source, dict):
            return None
        return {"key": str(rec["key"]), "age_s": max(0, round(age)),
                "text": {str(k): str(v)[:ADVISOR_TEXT_MAX] for k, v in text.items()},
                "source": {str(k): "model" if v == "model" else "rule" for k, v in source.items()}}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def tank_state(io, runtime, advisor_conf=None, settings=None):
    """settings (tank.toml): when given, the outputs go through the watchdog (tankio.read_outputs)
    and "watchdog" carries its state file; without it the PLC's outputs are shown as read."""
    outputs = (tankio.read_outputs(io, settings) if settings else io.read_outputs()) or {}
    status = io.runtime_status() if hasattr(io, "runtime_status") else runtime.value if runtime else None
    wd = tankio.watchdog_state(settings) if settings else None
    return {"level": io.read_level(), "stop": io.read_stop(), "pump": outputs.get("pump"),
            "alarm": outputs.get("alarm"), "runtime": status,
            "advisor": advisor_state(advisor_conf) if advisor_conf else None,
            "watchdog": {"state": str(wd.get("state")), "safe": wd.get("safe") is True,
                         "trips": wd.get("trips")} if wd else None}


def make_handler(io, page, runtime=None, advisor_conf=None, settings=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "tank-web"

        def _send(self, code, body, ctype):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code, value):
            self._send(code, json.dumps(value), "application/json")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, page, "text/html; charset=utf-8")
            elif self.path in STATIC:
                self._send(200, (HERE / STATIC[self.path]).read_bytes(), "text/javascript; charset=utf-8")
            elif self.path == "/api/tank":
                self._json(200, tank_state(io, runtime, advisor_conf, settings))
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/stop":
                return self._json(404, {"error": "not found"})
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 1024)
                on = json.loads(self.rfile.read(length) or b"{}")["on"]
                if not isinstance(on, bool):
                    raise TypeError
            except (ValueError, KeyError, TypeError):
                return self._json(400, {"error": "send {\"on\": true} or {\"on\": false}"})
            ok = io.set_stop(on)
            self._json(200 if ok else 502, {"stop": on if ok else None})

        def log_message(self, *_args):
            pass

    return Handler


def apply_overrides(settings, args):
    """Command-line values win over tank.toml (the Linux reference maps ports to random host ports)."""
    if args.port:
        settings["web"]["port"] = args.port
    if args.runtime_url:
        settings["web"]["runtime_url"] = args.runtime_url
    for flag, prefix in ((args.plant, "plant"), (args.runtime, "runtime")):
        if flag:
            host, _, port = flag.rpartition(":")
            settings["modbus"][f"{prefix}_host"], settings["modbus"][f"{prefix}_port"] = host, int(port)
    return settings


def main(argv=None):
    parser = argparse.ArgumentParser(description="tank demo web page")
    parser.add_argument("--io", choices=["devfs", "modbus"], default="devfs")
    parser.add_argument("--config", help="settings file (default: tank.toml next to this script)")
    parser.add_argument("--port", type=int, help="override [web].port")
    parser.add_argument("--plant", metavar="HOST:PORT", help="override the plant's Modbus server")
    parser.add_argument("--runtime", metavar="HOST:PORT", help="override the runtime's Modbus server")
    parser.add_argument("--runtime-url", help="override [web].runtime_url")
    args = parser.parse_args(argv)
    settings = apply_overrides(tankio.load_settings(args.config), args)
    web = settings["web"]
    runtime = None
    if args.io == "devfs":
        io = tankio.DevfsIo(settings)
    else:
        io = tankio.ModbusIo(settings)
        runtime = RuntimeStatus(web["runtime_url"], os.environ.get("OPENPLC_USER"),
                                os.environ.get("OPENPLC_PASSWORD"), web["status_every_s"])
        threading.Thread(target=runtime.loop, daemon=True).start()
    server = ThreadingHTTPServer((web["host"], web["port"]), make_handler(io, render_page(settings), runtime,
                                                                      settings["advisor"], settings))
    print(f"web: http://{web['host']}:{web['port']}/ io={args.io}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
