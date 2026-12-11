# SPDX-License-Identifier: GPL-3.0-only
"""Settings and I/O for the tank demo (stdlib only): `tank.toml`, and two ways to reach the PLC.

ModbusIo: the plant's own Modbus server holds the inputs (level, stop input), the runtime's Modbus
server publishes the outputs (pump, alarm). DevfsIo: everything through `/dev/openplc` files.
Both offer the same five calls, so plant.py and web.py do not care which one runs.
"""
import json
import threading
import tomllib
from pathlib import Path

import modbus

HERE = Path(__file__).resolve().parent


def load_settings(path=None):
    with open(path or HERE / "tank.toml", "rb") as fh:
        return tomllib.load(fh)


def watchdog_state(settings):
    """The openplc-wd state file (tank.toml [watchdog], ADR 0040) as a dict; None when there is no
    watchdog, no file yet, or the file cannot be read."""
    path = (settings.get("watchdog") or {}).get("state_file")
    if not path:
        return None
    try:
        rec = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


def read_outputs(io, settings):
    """The outputs the plant must act on: the watchdog's safe_outputs while it has tripped (the
    device is then not read at all), otherwise what the PLC publishes."""
    wd = watchdog_state(settings)
    if wd is not None and wd.get("safe") is True:
        return {k: bool(v) for k, v in settings["watchdog"]["safe_outputs"].items()}
    return io.read_outputs()


class ModbusIo:
    """Inputs live in `image` (plant.py, in-process) or on the plant's server (web.py, a client)."""

    def __init__(self, settings, image=None):
        self.cfg = settings["modbus"]
        self.sig = settings["signals"]
        self.image = image
        self._clients = {}
        self._lock = threading.Lock()  # web.py serves requests from several threads

    def _client(self, which):
        if which not in self._clients:
            host = self.cfg["runtime_host"] if which == "runtime" else _local(self.cfg["plant_host"])
            port = self.cfg["runtime_port"] if which == "runtime" else self.cfg["plant_port"]
            self._clients[which] = modbus.Client(host, port, timeout=self.cfg["timeout_s"])
        return self._clients[which]

    def _ask(self, which, call):
        with self._lock:
            try:
                return call(self._client(which))
            except (OSError, modbus.ModbusError):
                client = self._clients.pop(which, None)
                if client:
                    client.close()
                return None

    def close(self):
        with self._lock:
            for client in self._clients.values():
                client.close()
            self._clients.clear()

    def write_level(self, value):
        reg = self.sig["level"]["register"]
        if self.image is not None:
            with self.image.lock:
                self.image.registers[reg] = value
        else:
            self._ask("plant", lambda c: c.write_register(reg, value))

    def read_level(self):
        reg = self.sig["level"]["register"]
        if self.image is not None:
            return self.image.registers[reg]
        got = self._ask("plant", lambda c: c.read_input_registers(reg, 1))
        return got[0] if got else None

    def set_stop(self, on):
        bit = self.sig["stop_input"]["bit"]
        if self.image is not None:
            with self.image.lock:
                self.image.bits[bit] = bool(on)
            return True
        return self._ask("plant", lambda c: c.write_coil(bit, bool(on)) or True) is not None

    def read_stop(self):
        bit = self.sig["stop_input"]["bit"]
        if self.image is not None:
            return self.image.bits[bit]
        got = self._ask("plant", lambda c: c.read_discrete_inputs(bit, 1))
        return got[0] if got else None

    def read_outputs(self):
        """{"pump": bool, "alarm": bool}, or None while the runtime's Modbus server does not answer."""
        first = min(self.sig["pump"]["coil"], self.sig["alarm"]["coil"])
        count = max(self.sig["pump"]["coil"], self.sig["alarm"]["coil"]) - first + 1
        bits = self._ask("runtime", lambda c: c.read_coils(first, count))
        if bits is None:
            return None
        return {name: bool(bits[self.sig[name]["coil"] - first]) for name in ("pump", "alarm")}


class DevfsIo:
    """The same calls over the qnx_resmgr files: one decimal value per file."""

    def __init__(self, settings):
        self.root = Path(settings["devfs"]["root"])
        self.sig = settings["signals"]

    def _path(self, name):
        return self.root / self.sig[name]["devfs"]

    def _read(self, name):
        try:
            return int(self._path(name).read_text().strip() or 0)
        except (OSError, ValueError):
            return None

    def _write(self, name, value):
        try:
            self._path(name).write_text(f"{int(value)}\n")
            return True
        except OSError:
            return False

    def write_level(self, value):
        self._write("level", value)

    def read_level(self):
        return self._read("level")

    def set_stop(self, on):
        return self._write("stop_input", bool(on))

    def read_stop(self):
        got = self._read("stop_input")
        return None if got is None else bool(got)

    def read_outputs(self):
        pump, alarm = self._read("pump"), self._read("alarm")
        if pump is None or alarm is None:
            return None
        return {"pump": bool(pump), "alarm": bool(alarm)}

    def runtime_status(self):
        """The PLC state word from the status file's "plc=" line (for example RUNNING), as the REST
        path shows it. The other lines (plugin state, scan counter, image sizes) are not shown."""
        try:
            text = (self.root / "status").read_text()
        except OSError:
            return None
        for line in text.splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "plc" and value.strip():
                return value.strip()
        return None


def _local(host):
    return "127.0.0.1" if host in ("0.0.0.0", "") else host
