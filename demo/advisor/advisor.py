#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tank advisor (stdlib only), OUTSIDE the PLC loop. Educational prototype, not for controlling real machinery.

A separate process, started as a user that is not root and has no QNX abilities, reads the tank's
files under /dev/openplc (status, level, stop input, pump, alarm) and says in plain English and
Malay what the tank is doing. It never writes: the PLC program decides, the advisor explains.

Two ways to word the explanation:
  rule   sentences from teks.json, picked by the PLC state and the thresholds read from the PLC
         program itself (tank.st). Needs no network; always available.
  model  the same data sent to a chat-completions endpoint (URL and model from advisor.conf or the
         env LLM_URL / LLM_MODEL, key from the env LLM_KEY only). Any failure falls back to the
         rule sentence, and the PLC never waits for it.

  python3 advisor.py --count 3                 # three looks, interval from advisor.toml
  python3 advisor.py --mode rule --count 0     # forever, rules only
  python3 advisor.py --probe-write             # try to open pump and stop input for writing; expect EACCES

Each look is also written to the state file named in tank.toml [advisor] (outside /dev/openplc), so the
tank page can show it. That file is the advisor's only write.
"""
import argparse
import errno
import json
import os
import re
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from wake import ChangeWait  # noqa: E402
SIGNALS = ("level", "stop_input", "pump", "alarm")


def load_settings(path=None):
    """advisor.toml, with the tank settings and the program's thresholds attached."""
    path = Path(path or HERE / "advisor.toml")
    with open(path, "rb") as fh:
        cfg = tomllib.load(fh)
    base = path.parent
    with open(base / cfg["advisor"]["tank_settings"], "rb") as fh:
        cfg["tank"] = tomllib.load(fh)
    cfg["limits"] = read_thresholds(base / cfg["advisor"]["program_source"], cfg["thresholds"])
    cfg["base"] = base
    return cfg


def read_thresholds(st_path, names):
    """{"low": 300, ...} from `NAME : INT := value;` lines of a Structured Text file."""
    text = Path(st_path).read_text()
    out = {}
    for key, name in names.items():
        m = re.search(r"\b" + re.escape(name) + r"\s*:\s*INT\s*:=\s*(-?\d+)\s*;", text)
        if not m:
            raise ValueError(f"{st_path}: constant {name} not found")
        out[key] = int(m.group(1))
    return out


def load_text(path=None):
    with open(path or HERE / "teks.json", encoding="utf-8") as fh:
        return json.load(fh)


class Device:
    """Read-only view of the tank files. Every open here is for reading."""

    def __init__(self, tank, root=None):
        self.root = Path(root or tank["devfs"]["root"])
        self.files = {name: tank["signals"][name]["devfs"] for name in SIGNALS}

    def path(self, name):
        return self.root / self.files[name]

    def _int(self, name):
        try:
            return int(self.path(name).read_text().strip())
        except (OSError, ValueError):
            return None

    def snapshot(self):
        """{"plc": "RUNNING"|..., "level": int, "stop_input": 0/1, "pump": 0/1, "alarm": 0/1}; plc None = no device."""
        try:
            status = (self.root / "status").read_text()
        except OSError:
            return {"plc": None}
        snap = {"plc": "unknown"}
        for line in status.splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "plc" and value.strip():
                snap["plc"] = value.strip()
        for name in SIGNALS:
            snap[name] = self._int(name)
        return snap


def classify(snap, lim):
    """Message key in teks.json for one snapshot."""
    if snap.get("plc") is None:
        return "no_device"
    if snap["plc"] != "RUNNING":
        return "plc_not_running"
    if any(snap.get(name) is None for name in SIGNALS):
        return "no_values"
    level, pump = snap["level"], bool(snap["pump"])
    if snap["alarm"]:
        return "alarm"
    if snap["stop_input"]:
        return "anomaly_stop_pump" if pump else "stop_held"
    if level < lim["low"] and not pump:
        return "anomaly_low_pump_off"
    if level > lim["high"] and pump:
        return "anomaly_high_pump_on"
    return "filling" if pump else "draining"


def trend(prev, cur, band, pump=None, prev_pump=None):
    """Trend key for the level between two looks. It must agree with the pump: when the pump switched
    between the looks, or the level moved against the pump (rising with the pump off, falling with it on),
    the two looks straddle a switch and the key is trend_switched, never a direction that contradicts it."""
    if prev is None or cur is None:
        return "trend_unknown"
    if pump is not None and prev_pump is not None and bool(pump) != bool(prev_pump):
        return "trend_switched"
    if abs(cur - prev) <= band:
        return "trend_steady"
    rising = cur > prev
    if pump is not None and rising != bool(pump):
        return "trend_switched"
    return "trend_rising" if rising else "trend_falling"


def rule_text(key, snap, lim, trend_key, words):
    return words[key].format(level=snap.get("level"), state=snap.get("plc"), trend=words[trend_key], **lim)


def model_conf(cfg, env=os.environ):
    """{"url", "model", "key"} when all three are set, else None. The key comes only from the env."""
    found = {}
    conf = cfg["base"] / cfg["model"]["conf"]
    if conf.is_file():
        for line in conf.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in ("url", "model") and not line.lstrip().startswith("#"):
                found[key.strip()] = value.strip()
    for key, var in (("url", "LLM_URL"), ("model", "LLM_MODEL"), ("key", "LLM_KEY")):
        if env.get(var):
            found[key] = env[var]
    return found if all(found.get(k) for k in ("url", "model", "key")) else None


class EmptyAnswer(ValueError):
    """The endpoint answered without text (for example the token limit was reached first)."""


def ask_model(mc, cfg, words, snap, rule, opener=urllib.request.urlopen):
    """One chat-completions call; returns the answer text or raises."""
    body = {
        "model": mc["model"],
        "max_tokens": cfg["model"]["max_tokens"],
        "messages": [
            {"role": "system", "content": words["model_system"]},
            {"role": "user", "content": words["model_user"].format(data=json.dumps(snap, sort_keys=True), rule=rule)},
        ],
    }
    req = urllib.request.Request(mc["url"], data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + mc["key"]})
    with opener(req, timeout=cfg["model"]["timeout_s"]) as resp:
        answer = json.load(resp)["choices"][0]["message"]["content"]
    answer = " ".join(str(answer).split())
    if not answer:
        raise EmptyAnswer("empty answer")
    return answer


def why(exc):
    """Short failure reason for the log: class name and HTTP code only, never the URL or the key."""
    code = getattr(exc, "code", None)
    return type(exc).__name__ + (f" {code}" if isinstance(code, int) else "")


def probe_write(dev, names=("pump", "stop_input")):
    """Try to open each file for writing (nothing is written). [(file, "refused (EACCES)" | "ALLOWED")]."""
    out = []
    for name in names:
        try:
            fd = os.open(dev.path(name), os.O_WRONLY)
        except OSError as exc:
            out.append((dev.files[name], f"refused ({errno.errorcode.get(exc.errno, exc.errno)})"))
        else:
            os.close(fd)
            out.append((dev.files[name], "ALLOWED"))
    return out


def state_path(path, devfs_root):
    """The state file as a Path, or None when unset. Refused inside the devfs root: the advisor writes nothing there."""
    if not path:
        return None
    path, root = Path(os.path.abspath(path)), Path(os.path.abspath(devfs_root))
    if path == root or root in path.parents:
        raise ValueError(f"state file {path} is inside {root}; the advisor only reads there")
    return path


def publish(path, record):
    """Write one look to path: a new file next to it, then a rename, so a reader never sees half a record."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(tmp, flags, 0o644)
    except FileExistsError:
        os.unlink(tmp)
        fd = os.open(tmp, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False)
    os.replace(tmp, path)


def look(n, dev, cfg, text, mode, mc, prev, out=print, opener=urllib.request.urlopen, record=None):
    """One look: a state line, then per language a rule line and (model mode) a model line.
    prev is the snapshot returned by the previous look (None on the first one).
    record, when given, receives {"at", "key", "mode", "text": {lang: sentence}, "source": {lang: rule|model}}."""
    snap = dev.snapshot()
    key = classify(snap, cfg["limits"])
    prev = prev or {}
    tkey = trend(prev.get("level"), snap.get("level"), cfg["advisor"]["steady_band"],
                 snap.get("pump"), prev.get("pump"))
    out(f"look {n}: plc={snap.get('plc')} level={snap.get('level')} pump={snap.get('pump')} "
        f"alarm={snap.get('alarm')} stop={snap.get('stop_input')} -> {key}")
    said, source = {}, {}
    for lang in cfg["advisor"]["langs"]:
        rule = rule_text(key, snap, cfg["limits"], tkey, text[lang])
        out(f"rule {lang}: {rule}")
        said[lang], source[lang] = rule, "rule"
        if mode == "model":
            try:
                said[lang] = ask_model(mc, cfg, text[lang], snap, rule, opener)
                source[lang] = "model"
                out(f"model {lang}: {said[lang]}")
            except Exception as exc:  # any failure: the rule sentence stands
                out(f"model {lang}: no answer ({why(exc)}); the rule sentence stands")
    if record:
        record({"at": time.time(), "key": key, "mode": mode, "text": said, "source": source})
    return snap


def main(argv=None):
    p = argparse.ArgumentParser(description="tank advisor, outside the PLC loop (reads /dev/openplc only)")
    p.add_argument("--config", help="settings file (default: advisor.toml next to this script)")
    p.add_argument("--root", help="devfs root (default: tank.toml [devfs].root)")
    p.add_argument("--mode", choices=["auto", "rule", "model"], default="auto",
                   help="auto = model when URL, model and key are set, else rule")
    p.add_argument("--count", type=int, default=1, help="number of looks; 0 = until stopped")
    p.add_argument("--probe-write", action="store_true", help="try to open outputs/inputs for writing and stop")
    p.add_argument("--state-file", help="where each look is written for the tank page (default: tank.toml "
                   "[advisor].state_file; empty = none)")
    a = p.parse_args(argv)
    cfg = load_settings(a.config)
    dev = Device(cfg["tank"], a.root)
    sf = a.state_file if a.state_file is not None else cfg["tank"].get("advisor", {}).get("state_file", "")
    try:
        sf = state_path(sf, dev.root)
    except ValueError as exc:
        print(f"advisor: {exc}", file=sys.stderr)
        return 2
    out = lambda s: print(s, flush=True)  # noqa: E731
    out(f"advisor: uid={os.getuid()} gid={os.getgid()} thresholds low={cfg['limits']['low']} "
        f"high={cfg['limits']['high']} alarm={cfg['limits']['alarm']}")
    if a.probe_write:
        res = probe_write(dev)
        for f, r in res:
            out(f"write {f}: {r}")
        return 2 if any(r == "ALLOWED" for _, r in res) else 0
    mc = model_conf(cfg) if a.mode != "rule" else None
    if a.mode == "model" and not mc:
        out("model: not configured (url, model and LLM_KEY needed); using rules")
    mode = "model" if mc else "rule"
    out(f"mode: {mode}")
    text = load_text(cfg["base"] / "teks.json")
    record = None
    if sf:
        def record(rec):
            try:
                publish(sf, rec)
            except OSError as exc:  # the page loses the panel; the advisor keeps explaining on stdout
                out(f"state file: not written ({type(exc).__name__})")
    wake_on = [s for s in cfg["advisor"].get("wake_on", []) if s in SIGNALS]
    waiter = ChangeWait([dev.path(s) for s in wake_on], cfg["advisor"].get("wake_min_s", 0))
    out(f"wake: {'on a change of ' + ' or '.join(wake_on) if waiter.notify else 'every interval'}")
    n, prev = 0, None
    try:
        while a.count == 0 or n < a.count:
            n += 1
            waiter.mark()
            prev = look(n, dev, cfg, text, mode, mc, prev, out, record=record)
            if a.count == 0 or n < a.count:
                if waiter.wait(cfg["advisor"]["interval_s"]):
                    out(f"wake: {' or '.join(wake_on)} changed")
    finally:
        waiter.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
