#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compatibility matrix: third-party OpenPLC programs built with the real Editor and run on the runtime.

  python3 scripts/compat.py build [--only ID]...       fetch, wrap, Editor build (on this machine)
  python3 scripts/compat.py run --url URL --admin-file F [--only ID]... [--restore ZIP]   (target)
  python3 scripts/compat.py report <out.md>            table from the list + build + run results

The list is tests/compat/programs.json (repository, pinned commit, path, licence, sha256). The programs
are not vendored: `build` fetches each file at its commit into $OPENPLC_QNX_STATE/compat/src, checks the
sha256, wraps it into an Editor v4 project (scripts/compat-project.py) and builds it with
scripts/editor-build.sh into compat/out/<id>/program.zip. `run` uploads each program.zip through the
REST API (scripts/rtclient.py), waits for the compile on the runtime, starts it, checks it is still
RUNNING after HOLD_S seconds, checks the debug WebSocket reports the payload's MD5, and stops it.
scripts/qnx-compat.sh runs `run` against the QNX target and writes results/qnx/compat.{log,md}.
A failure is a result, not an error: every program gets a row with the step that failed and why.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
LIST = REPO / "tests" / "compat" / "programs.json"
STATE = Path(os.environ.get("OPENPLC_QNX_STATE", Path.home() / ".local/state/openplc-qnx")) / "compat"
RAW_URL = "https://raw.githubusercontent.com/{repo}/{commit}/{path}"
HOLD_S = 5
COMPILE_TIMEOUT_S = 600
REASON_LINES = re.compile(r"error|abort|cannot|undefined reference|unsupported|not (found|declared|defined)", re.I)

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tests" / "e2e"))


def programs(only=()):
    rows = json.loads(LIST.read_text())["programs"]
    return [p for p in rows if not only or p["id"] in only]


def source_url(p):
    return RAW_URL.format(**p)


def wrapper():
    spec = importlib.util.spec_from_file_location("compat_project", HERE / "compat-project.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reason_from(text, limit=3):
    """The first few lines that say why something failed, timestamps dropped."""
    lines = [re.sub(r"^\[[^\]]*\]:?\s*", "", ln).strip() for ln in text.splitlines()]
    picked = [ln for ln in lines if ln and REASON_LINES.search(ln)]
    return " / ".join(picked[:limit])


def fetch(p):
    path = STATE / "src" / f"{p['id']}.st"
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != p["sha256"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(source_url(p), timeout=60) as response:
            data = response.read()
        digest = hashlib.sha256(data).hexdigest()
        if digest != p["sha256"]:
            raise ValueError(f"sha256 {digest} != {p['sha256']} for {source_url(p)}")
        path.write_bytes(data)
    return path


def build_one(p, wrap):
    out = STATE / "out" / p["id"]
    result = {"id": p["id"], "wrap": False, "editor": False, "reason": ""}
    try:
        src = fetch(p)
        project, pous = wrap.build(src.read_text(errors="replace"), p["id"].replace("-", "_"))
    except wrap.Unsupported as error:
        result["reason"] = f"wrapper: {error}"
        return result
    proj = STATE / "proj" / p["id"]
    subprocess.run(["rm", "-rf", str(proj), str(out)], check=True)
    wrap.write(project, pous, proj)
    result["wrap"] = True
    env = dict(os.environ, PROJECT_SRC=str(proj), PAYLOAD_OUT=str(out))
    run = subprocess.run(["bash", str(HERE / "editor-build.sh")], env=env, capture_output=True, text=True)
    work = Path(os.environ.get("OPENPLC_QNX_STATE", Path.home() / ".local/state/openplc-qnx")) / "editor" / "work"
    console = work / "editor-console.txt"
    text = console.read_text(errors="replace") if console.exists() else ""
    out.mkdir(parents=True, exist_ok=True)
    (out / "editor-console.txt").write_text(text)
    result["editor"] = run.returncode == 0 and (out / "program.zip").exists()
    strucpp = re.search(r"STruC\+\+ available at version ([0-9.]+)", text)
    result["strucpp"] = strucpp.group(1) if strucpp else ""
    if not result["editor"]:
        result["reason"] = "Editor: " + (reason_from(text) or reason_from(run.stderr) or f"exit {run.returncode}")
    (out / "build.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def cmd_build(args):
    wrap = wrapper()
    failed = 0
    for p in programs(args.only):
        r = build_one(p, wrap)
        out = STATE / "out" / p["id"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "build.json").write_text(json.dumps(r, indent=2) + "\n")
        print(f"build {p['id']}: {'ok' if r['editor'] else 'FAILED ' + r['reason']}", flush=True)
        failed += not r["editor"]
    print(f"build: {len(programs(args.only)) - failed} of {len(programs(args.only))} built")
    return 0


def payload_md5(zip_path):
    with zipfile.ZipFile(zip_path) as zf:
        return json.loads(zf.read("debug-map.json"))["md5"]


def run_one(rt, p):
    """Steps for one program on a logged-in runtime: [(step, ok, detail)] stopping at the first failure."""
    import debugws
    from rtclient import zip_payload

    payload = STATE / "out" / p["id"] / "program.zip"
    steps = []

    def step(name, ok, detail):
        steps.append({"step": name, "ok": bool(ok), "detail": str(detail)})
        print(f"  {'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
        return ok

    if not step("Editor build", payload.exists(), "program.zip" if payload.exists() else "no program.zip"):
        return steps
    rt.call("GET", "stop-plc")
    rt.wait_status("STOPPED", 30)
    status, body = rt.upload(zip_payload(payload))
    if not step("upload", status == 200, f"HTTP {status}"):
        return steps
    body = rt.wait_compiled(COMPILE_TIMEOUT_S)
    logs = "\n".join(body.get("logs") or [])
    if not step("compile on the runtime", body.get("status") == "SUCCESS",
                f"status={body.get('status')} exit_code={body.get('exit_code')}"
                + ("" if body.get("status") == "SUCCESS" else f"; {reason_from(logs)}")):
        return steps
    rt.call("GET", "start-plc")
    if not step("start, status RUNNING", rt.wait_status("RUNNING", 30), rt.status()):
        return steps
    time.sleep(HOLD_S)
    if not step(f"still RUNNING after {HOLD_S} s", "RUNNING" in str(rt.status()), rt.status()):
        return steps
    want = payload_md5(payload)
    try:
        session = debugws.DebugSession(rt.url, rt.token)
        md5, _order = debugws.parse_md5(session.command(debugws.md5_command()))
        session.close()
    except (debugws.DebugError, OSError) as err:
        md5 = f"debug WebSocket: {err}"
    step("debug WebSocket MD5 = payload", md5 == want, f"GET_MD5 {md5} (payload {want})")
    rt.call("GET", "stop-plc")
    step("stop, status STOPPED", rt.wait_status("STOPPED", 30), rt.status())
    return steps


def cmd_run(args):
    from rtclient import Runtime, wait_until

    rt = Runtime(args.url)
    if wait_until(120, 2, rt.version) is None:
        print("run: the runtime does not answer /api/version", file=sys.stderr)
        return 1
    print(rt.admin(args.admin_file))
    if rt.token is None:
        return 1
    results = {}
    for p in programs(args.only):
        print(f"program {p['id']} ({p['repo']} {p['path']} @ {p['commit'][:12]})", flush=True)
        results[p["id"]] = run_one(rt, p)
    (STATE / "run.json").write_text(json.dumps(results, indent=2) + "\n")
    if args.restore:
        # Leave the lab as it was found: the tank program back on the runtime, compiled, stopped.
        from rtclient import zip_payload
        status, _ = rt.upload(zip_payload(args.restore))
        body = rt.wait_compiled(COMPILE_TIMEOUT_S)
        print(f"restore {Path(args.restore).name}: upload HTTP {status}, compile {body.get('status')}")
    passed = sum(all(s["ok"] for s in r) and len(r) > 1 for r in results.values())
    print(f"compat: {passed} of {len(results)} programs compiled and ran on the runtime")
    return 0


def outcome(steps, build):
    if not steps:
        return "not run", ""
    failed = next((s for s in steps if not s["ok"]), None)
    if failed is None:
        return "pass", "compiled, RUNNING, MD5 matches, stopped"
    if failed["step"] == "Editor build":
        return "fail (Editor)", build.get("reason", "") or failed["detail"]
    return f"fail ({failed['step']})", failed["detail"]


def cmd_report(args):
    run = json.loads((STATE / "run.json").read_text())
    rows = []
    for p in programs():
        build_file = STATE / "out" / p["id"] / "build.json"
        build = json.loads(build_file.read_text()) if build_file.exists() else {}
        result, why = outcome(run.get(p["id"], []), build)
        if p.get("note"):
            # The note says the cause in words; keep only the first clause of the raw compiler output.
            why = f"{why.split(';')[0]}; {p['note']}" if result != "pass" else why
        link = f"https://github.com/{p['repo']}/blob/{p['commit']}/{p['path']}"
        rows.append(f"| [{p['repo']}]({link}) | `{p['path']}` | `{p['commit'][:12]}` | {p['license']} | {result} | "
                    f"{why.replace('|', '/')} |")
    passed = sum("| pass |" in r for r in rows)
    text = [
        "# Compatibility matrix: third-party OpenPLC programs on the QNX target",
        "",
        f"Target: `{args.uname}`" if args.uname else "Target: not recorded",
        "",
        "Generated by `scripts/qnx-compat.sh` (`scripts/compat.py report`). The raw run is `results/qnx/compat.log`,",
        "which starts with the target's `uname -a`. The list and pinned commits are `tests/compat/programs.json`.",
        "The programs are not copied into this repository; each is fetched at the commit shown and checked by sha256.",
        "",
        "Each program is wrapped into an Editor v4 project without editing its POUs (`scripts/compat-project.py`:",
        "one POU per file, the CONFIGURATION block into project.json, a Modbus TCP server sized to its outputs and",
        "a Modbus TCP remote device for its inputs), built with the OpenPLC Editor, uploaded through the REST API,",
        "compiled on the target, started, checked RUNNING after a hold, checked by the debug WebSocket MD5, and stopped.",
        "Pass means the program builds and runs; it does not mean its plant logic was exercised.",
        "",
        f"**{passed} of {len(rows)} programs pass.**",
        "",
        "| Repository | File | Commit | Licence | Result | Detail |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
    ]
    Path(args.out).write_text("\n".join(text))
    print(f"report: {passed} of {len(rows)} pass -> {args.out}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--only", action="append", default=[])
    r = sub.add_parser("run")
    r.add_argument("--url", required=True)
    r.add_argument("--admin-file", required=True)
    r.add_argument("--only", action="append", default=[])
    r.add_argument("--restore", help="program.zip to upload and compile after the run")
    o = sub.add_parser("report")
    o.add_argument("out")
    o.add_argument("--uname", default="", help="the target's uname -a (first line of compat.log)")
    args = ap.parse_args(argv)
    return {"build": cmd_build, "run": cmd_run, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
