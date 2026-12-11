#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Lab checker (stdlib only): `openplc-ctl check <lab>` runs this. Educational prototype, not for
controlling real machinery.

The checker becomes the sensor. For each step of a lab file (for example demo/tank/check.toml) it
writes the step's inputs to the qnx_resmgr files under /dev/openplc, waits until the PLC has scanned
at least twice with them, then reads the outputs until they match or the step's time runs out, and
prints PASS or FAIL for the step. Steps, signal files, limits and every printed word live in the lab
file, so a lecturer writes a new lab without touching this code (ADR 0044).

  python3 labcheck.py demo/tank/check.toml             # English
  python3 labcheck.py demo/tank/check.toml --lang ms   # Malay

Before the steps: the device must exist, the status file must say plc=RUNNING and every signal file
must be there. After each step the inputs are read back; one that no longer holds what the checker
wrote means another writer (the plant simulator) is running, which is reported instead of a wrong
FAIL. The inputs are put back as they were at the end. No timing figures are printed.
Exit 0 when every step passed, 1 when one failed or a check before the steps failed, 2 on a bad
lab file or arguments.
"""
import argparse
import sys
import time
import tomllib
from pathlib import Path

SCANS_PER_STEP = 2  # whole PLC scans that must start after the last write before outputs count


class LabError(Exception):
    """The lab file itself is wrong (exit 2)."""


def load_lab(path):
    try:
        with open(path, "rb") as fh:
            lab = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise LabError(f"cannot read lab file {path}: {exc}") from exc
    check, signals, steps = lab.get("check"), lab.get("signals"), lab.get("step")
    if not isinstance(check, dict) or not isinstance(signals, dict) or not steps:
        raise LabError(f"{path}: needs [check], [signals] and at least one [[step]]")
    for name, sig in signals.items():
        if not isinstance(sig, dict) or not sig.get("file") or sig.get("kind") not in ("input", "output"):
            raise LabError(f"{path}: signal {name} needs file and kind = input or output")
    for i, step in enumerate(steps, 1):
        for key, kind in (("set", "input"), ("expect", "output")):
            for name in step.get(key, {}):
                if signals.get(name, {}).get("kind") != kind:
                    raise LabError(f"{path}: step {i} {key} names {name}, which is not an {kind} signal")
        if not step.get("expect"):
            raise LabError(f"{path}: step {i} expects nothing")
        if not isinstance(step.get("title"), dict):
            raise LabError(f"{path}: step {i} needs a title table")
    return lab


class Device:
    """The qnx_resmgr files: one decimal value per file, and a key=value status file."""

    def __init__(self, root):
        self.root = Path(root)

    def path(self, rel):
        return self.root / rel

    def read(self, rel):
        try:
            return int(self.path(rel).read_text().strip() or 0)
        except (OSError, ValueError):
            return None

    def write(self, rel, value):
        """None when written, else the error text."""
        try:
            with open(self.path(rel), "w") as fh:
                fh.write(f"{int(value)}\n")
            return None
        except OSError as exc:
            return exc.strerror or str(exc)

    def status(self):
        try:
            text = self.path("status").read_text()
        except OSError:
            return {}
        out = {}
        for line in text.splitlines():
            key, _, value = line.partition("=")
            out[key.strip()] = value.strip()
        return out

    def cycles(self):
        try:
            return int(self.status().get("cycles", ""))
        except ValueError:
            return None


class Checker:
    def __init__(self, lab, lang="en", device=None, out=None, clock=time.monotonic, sleep=time.sleep):
        self.lab, self.check, self.signals = lab, lab["check"], lab["signals"]
        words = lab.get("words", {})
        if lang not in words:
            raise LabError(f"the lab file has no [words.{lang}]")
        self.lang, self.w = lang, words[lang]
        self.dev = device or Device(self.check.get("devfs", "/dev/openplc"))
        self.out = out or sys.stdout
        self.clock, self.sleep = clock, sleep
        self.settle = float(self.check.get("settle_s", 3))
        self.poll = float(self.check.get("poll_s", 0.05))

    def say(self, text):
        print(text, file=self.out, flush=True)

    def word(self, key, **kw):
        return self.w.get(key, key).format(**kw)

    def title(self, table):
        return table.get(self.lang) or table.get("en") or ""

    def file(self, name):
        return self.signals[name]["file"]

    def values(self, names):
        return {n: self.dev.read(self.file(n)) for n in names}

    def preflight(self):
        """[] when the device is ready, else the reasons it is not."""
        devfs = str(self.dev.root)
        if not self.dev.root.exists():
            return [self.word("no_devfs", devfs=devfs)]
        state = self.dev.status().get("plc") or "?"
        problems = []
        if state != "RUNNING":
            problems.append(self.word("not_running", state=state))
        for name in self.signals:
            if not self.dev.path(self.file(name)).exists():
                problems.append(self.word("no_file", file=f"{devfs}/{self.file(name)}"))
        return problems

    def wait_scans(self, start):
        """Wait until the cycle counter has moved SCANS_PER_STEP past start; False when it did not."""
        end = self.clock() + self.settle
        while True:
            now = self.dev.cycles()
            if start is None:
                start = now
            elif now is not None and now - start >= SCANS_PER_STEP:
                return True
            if self.clock() >= end:
                return False
            self.sleep(self.poll)

    def run_step(self, index, total, step):
        label = f"{self.word('step')} {index}/{total} {self.title(step['title'])}"
        want_set, want_out = step.get("set", {}), step["expect"]
        for name, value in want_set.items():
            err = self.dev.write(self.file(name), value)
            if err:
                self.say(f"{self.word('fail')} {label}: "
                         + self.word("no_write", file=f"{self.dev.root}/{self.file(name)}", error=err))
                return False
        if not self.wait_scans(self.dev.cycles()):
            self.say(f"{self.word('fail')} {label}: {self.word('no_scan')}")
            return False
        end = self.clock() + self.settle
        while True:
            got = self.values(want_out)
            if all(got[n] is not None and int(bool(got[n])) == int(bool(v)) for n, v in want_out.items()):
                break
            if self.clock() >= end:
                break
            self.sleep(self.poll)
        held = self.values(want_set)
        for name, value in want_set.items():
            if held[name] != int(value):
                self.say(f"{self.word('fail')} {label}: "
                         + self.word("moved", name=name, got=held[name], want=int(value)))
                return False
        shown = " ".join(f"{n}={got[n]}" for n in want_out)
        if all(got[n] is not None and int(bool(got[n])) == int(bool(v)) for n, v in want_out.items()):
            self.say(f"{self.word('pass')} {label}: {shown}")
            return True
        wanted = " ".join(f"{n}={int(bool(v))}" for n, v in want_out.items())
        self.say(f"{self.word('fail')} {label}: {self.word('want')} {wanted}, {self.word('got')} {shown}")
        return False

    def run(self):
        self.say(f"# {self.title(self.check.get('title', {}))}")
        problems = self.preflight()
        if problems:
            for p in problems:
                self.say(f"{self.word('fail')} {p}")
            return 1
        inputs = [n for n, s in self.signals.items() if s["kind"] == "input"]
        before = self.values(inputs)
        state = self.dev.status().get("plc")
        self.say(f"# {self.word('before')}: plc={state} "
                 + " ".join(f"{n}={v}" for n, v in self.values(self.signals).items()))
        steps = self.lab["step"]
        passed = 0
        try:
            for i, step in enumerate(steps, 1):
                passed += self.run_step(i, len(steps), step)
        finally:
            for name, value in before.items():
                if value is not None:
                    self.dev.write(self.file(name), value)
            self.say(f"# {self.word('restore')}: " + " ".join(f"{n}={v}" for n, v in before.items()))
        self.say(self.word("summary", passed=passed, total=len(steps)))
        return 0 if passed == len(steps) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a PLC program against a lab file's steps through /dev/openplc.")
    ap.add_argument("lab", help="lab file, for example demo/tank/check.toml")
    ap.add_argument("--lang", default="en", help="words from [words.<lang>] (en or ms)")
    ap.add_argument("--devfs", help="device root instead of [check].devfs (for tests)")
    args = ap.parse_args(argv)
    try:
        lab = load_lab(args.lab)
        checker = Checker(lab, args.lang, Device(args.devfs) if args.devfs else None)
    except LabError as exc:
        print(f"labcheck: {exc}", file=sys.stderr)
        return 2
    return checker.run()


if __name__ == "__main__":
    sys.exit(main())
