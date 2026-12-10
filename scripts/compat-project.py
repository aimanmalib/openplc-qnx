#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Wrap one third-party Structured Text file into an OpenPLC Editor v4 project folder (stdlib only).

  python3 scripts/compat-project.py <program.st> <project dir> [--name NAME]

The compatibility matrix (scripts/qnx-compat.sh, list in tests/compat/programs.json) builds programs
that other people wrote for OpenPLC v3 or for STruC++. Those files hold every POU in one file and,
for v3, a CONFIGURATION block. Editor v4 keeps one POU per file (pous/programs, pous/function-blocks,
pous/functions) and the task, the instances and the resource globals in project.json. This script
only moves text into that layout: POU bodies are copied byte for byte, nothing inside them is edited.
A file without CONFIGURATION gets one cyclic task (T#20ms) and one instance per PROGRAM.
Editor v4 builds a located variable only when something produces its address; OpenPLC v3 always had
a Modbus slave behind %IX/%QX/%IW/%QW/%MW/%MD/%ML, so the wrapper adds one Modbus TCP server sized to
the highest address the program uses (the same server block as the tank demo's project.json).
Inputs (%IX, %IW) need a device behind them in v4, as the tank demo's %IW0 has: the wrapper adds one
Modbus TCP remote device (the tank's plant address) with one read group per input the program uses.
Nothing has to answer there for the program to build and run; the inputs then keep their last value.

Exit 0 = project written; 2 = the file has something this layout cannot hold (TYPE blocks), with the
reason on stderr (the matrix records it as the result for that program).
"""
import argparse
import json
import re
import sys
from pathlib import Path

POU_FOLDERS = {"PROGRAM": "programs", "FUNCTION_BLOCK": "function-blocks", "FUNCTION": "functions"}
DEFAULT_INTERVAL = "T#20ms"
MODBUS_PORT = 502
# Located area -> (bufferMapping group, field, bits per address unit). Bit areas count bits.
AREAS = {
    "IX": ("discreteInputs", "ixBits", 8), "QX": ("coils", "qxBits", 8), "MX": ("coils", "mxBits", 8),
    "IW": ("inputRegisters", "iwCount", 1), "QW": ("holdingRegisters", "qwCount", 1),
    "MW": ("holdingRegisters", "mwCount", 1), "MD": ("holdingRegisters", "mdCount", 1),
    "ML": ("holdingRegisters", "mlCount", 1),
}
INPUT_GROUPS = {"IX": ("2", "BOOL"), "IW": ("4", "WORD")}  # Modbus function code, ioPoint type
PLANT = {"host": "127.0.0.1", "port": 5020, "timeout": 1000, "slaveId": 1, "cycleTime": 100}
LOCATED = re.compile(r"%([IQM])([XWDL])(\d+)(?:\.(\d+))?", re.I)
BLOCK = re.compile(
    r"^[ \t]*(PROGRAM|FUNCTION_BLOCK|FUNCTION|CONFIGURATION|TYPE)\b(.*?)^[ \t]*END_\1\b[ \t]*;?",
    re.M | re.S,
)


class Unsupported(Exception):
    pass


def strip_comments(text):
    return re.sub(r"\(\*.*?\*\)", " ", text, flags=re.S)


def split_blocks(text):
    """[(keyword, name, text)] for every top-level block, in file order."""
    blocks = []
    for m in BLOCK.finditer(text):
        kind = m.group(1)
        name = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)", m.group(2))
        blocks.append((kind, name.group(1) if name else "", m.group(0).strip() + "\n"))
    return blocks


def parse_configuration(text):
    """tasks, instances, globals from a v3 CONFIGURATION block."""
    body = strip_comments(text)
    tasks = []
    for m in re.finditer(r"\bTASK\s+(\w+)\s*\(([^)]*)\)", body, re.I):
        args = dict((k.upper(), v.strip()) for k, v in re.findall(r"(\w+)\s*:=\s*([^,]+)", m.group(2)))
        tasks.append({
            "name": m.group(1),
            "triggering": "Cyclic",
            "interval": args.get("INTERVAL", DEFAULT_INTERVAL),
            "priority": int(args.get("PRIORITY", "0")),
        })
    instances = [{"name": i, "program": p, "task": t}
                 for i, t, p in re.findall(r"\bPROGRAM\s+(\w+)\s+WITH\s+(\w+)\s*:\s*(\w+)", body, re.I)]
    globals_ = []
    for block in re.findall(r"\bVAR_GLOBAL\b(.*?)\bEND_VAR\b", body, re.S | re.I):
        for decl in filter(None, (d.strip() for d in block.split(";"))):
            globals_.append(parse_global(decl))
    return tasks, instances, globals_


def parse_global(decl):
    m = re.match(r"(\w+)\s*(?:AT\s+(%\S+)\s*)?:\s*(\w+)\s*(?::=\s*(.+))?$", decl, re.S | re.I)
    if not m:
        raise Unsupported(f"global declaration not understood: {decl!r}")
    var = {"name": m.group(1), "class": "global", "type": {"definition": "base-type", "value": m.group(3).upper()},
           "documentation": ""}
    if m.group(2):
        var["location"] = m.group(2)
    if m.group(4):
        var["initialValue"] = m.group(4).strip()
    return var


def buffer_mapping(text):
    """Smallest Modbus slave buffers that hold every located address in the text."""
    mapping = {}
    for area, kind, index, _bit in LOCATED.findall(strip_comments(text)):
        key = (area + kind).upper()
        if key not in AREAS:
            raise Unsupported(f"located area %{key} has no Modbus producer")
        group, field, unit = AREAS[key]
        size = (int(index) + 1) * unit
        mapping.setdefault(group, {})
        mapping[group][field] = max(size, mapping[group].get(field, 0))
    return mapping


def located(text):
    """Sorted distinct (area, index, bit) of every located address in the text."""
    found = set()
    for area, kind, index, bit in LOCATED.findall(strip_comments(text)):
        found.add(((area + kind).upper(), int(index), int(bit) if bit else 0))
    return sorted(found)


def remote_inputs(text):
    """One Modbus TCP remote device with a read group per %IX / %IW the program uses."""
    groups = []
    for area, index, bit in located(text):
        if area not in INPUT_GROUPS:
            continue
        code, kind = INPUT_GROUPS[area]
        offset = index * 8 + bit if area == "IX" else index
        where = f"%{area}{index}.{bit}" if area == "IX" else f"%{area}{index}"
        gid = f"{area.lower()}_{offset}"
        groups.append({
            "id": gid, "name": gid, "functionCode": code, "cycleTime": PLANT["cycleTime"], "offset": str(offset),
            "length": 1, "errorHandling": "keep-last-value",
            "ioPoints": [{"id": f"{gid}_0", "name": f"{gid}_0", "type": kind, "iecLocation": where, "alias": ""}],
        })
    if not groups:
        return []
    config = {"transport": "tcp", **{k: PLANT[k] for k in ("host", "port", "timeout", "slaveId")}, "ioGroups": groups}
    return [{"name": "plant", "protocol": "modbus-tcp", "modbusTcpConfig": config}]


def modbus_server(mapping):
    return {
        "name": "modbus_server",
        "protocol": "modbus-tcp",
        "modbusSlaveConfig": {
            "enabled": True, "transports": ["tcp"], "networkInterface": "0.0.0.0", "port": MODBUS_PORT,
            "bufferMapping": mapping,
        },
    }


def build(text, name):
    blocks = split_blocks(text)
    if any(kind == "TYPE" for kind, _, _ in blocks):
        raise Unsupported("user data types (TYPE ... END_TYPE) are not carried over by this wrapper")
    pous = [(kind, n, body) for kind, n, body in blocks if kind in POU_FOLDERS]
    programs = [n for kind, n, _ in pous if kind == "PROGRAM"]
    if not programs:
        raise Unsupported("no PROGRAM block")
    configs = [body for kind, _, body in blocks if kind == "CONFIGURATION"]
    if configs:
        tasks, instances, globals_ = parse_configuration(configs[0])
    else:
        tasks = [{"name": "task0", "triggering": "Cyclic", "interval": DEFAULT_INTERVAL, "priority": 1}]
        instances = [{"name": f"instance{i}", "program": p, "task": "task0"} for i, p in enumerate(programs)]
        globals_ = []
    if not tasks or not instances:
        raise Unsupported("CONFIGURATION has no TASK or no PROGRAM instance")
    mapping = buffer_mapping(text)
    project = {
        "meta": {"name": name, "type": "plc-project"},
        "data": {
            "dataTypes": [],
            "pous": [],
            "configuration": {"resource": {"tasks": tasks, "instances": instances, "globalVariables": globals_}},
            "libraries": [],
            "servers": [modbus_server(mapping)] if mapping else [],
            "remoteDevices": remote_inputs(text),
        },
    }
    return project, pous


def write(project, pous, out):
    out = Path(out)
    for kind, n, body in pous:
        path = out / "pous" / POU_FOLDERS[kind] / f"{n}.st"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    (out / "devices").mkdir(parents=True, exist_ok=True)
    (out / "devices" / "configuration.json").write_text(json.dumps(
        {"deviceBoard": "OpenPLC Runtime v4", "communicationPort": "", "runtimeIpAddress": ""}, indent=2) + "\n")
    (out / "devices" / "pin-mapping.json").write_text("[]\n")
    (out / "project.json").write_text(json.dumps(project, indent=2) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--name", default="compat")
    args = ap.parse_args(argv)
    try:
        project, pous = build(Path(args.source).read_text(errors="replace"), args.name)
    except Unsupported as error:
        print(f"compat-project: {error}", file=sys.stderr)
        return 2
    write(project, pous, args.out)
    print(f"compat-project: {len(pous)} POU(s), {len(project['data']['configuration']['resource']['instances'])} "
          f"instance(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
