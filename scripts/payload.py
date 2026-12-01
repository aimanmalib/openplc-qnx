#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack an Editor build output folder into the program.zip a Runtime v4 upload takes (stdlib only).

  python3 scripts/payload.py pack <build/OpenPLC Runtime v4/src> <out dir> --editor 4.3.5 --appimage-sha <sha>
  python3 scripts/payload.py check <out dir>
  python3 scripts/payload.py variant <program.zip> <out.zip> [--add NAME=FILE]... [--drop NAME]...

`pack` writes <out dir>/program.zip (files at the zip root, sorted, fixed timestamps, so the same
input gives the same bytes) and <out dir>/MANIFEST.txt (versions, PROGRAM_MD5, sha256 per file).
`check` re-reads both and fails if they disagree. `variant` writes a copy of a program.zip with
files added or dropped (in the same packed form), e.g. conf/qnx_resmgr.json: an upload enables
exactly the plugins whose conf/<plugin>.json is in the bundle (upstream plcapp_management.py). The files inside the zip are the Editor's own
output and keep their own licence lines (STruC++ runtime headers: GPL-3.0-only WITH
STruCpp-runtime-exception); nothing in them is edited here.
"""
import argparse
import hashlib
import io
import re
import sys
import zipfile
from pathlib import Path

FIXED_TIME = (1980, 1, 1, 0, 0, 0)
ZIP_NAME = "program.zip"
MANIFEST = "MANIFEST.txt"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def collect(src):
    src = Path(src)
    files = {p.relative_to(src).as_posix(): p.read_bytes() for p in sorted(src.rglob("*")) if p.is_file()}
    if "defines.h" not in files or "generated.hpp" not in files:
        raise ValueError(f"{src} is not an Editor Runtime v4 build output (no defines.h / generated.hpp)")
    return files


def program_md5(files):
    m = re.search(rb'#define PROGRAM_MD5 "([0-9a-f]{32})"', files.get("defines.h", b""))
    return m.group(1).decode() if m else ""


def build_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, files[name])
    return buf.getvalue()


def manifest(files, archive, editor, appimage_sha, strucpp):
    lines = [
        "# Tank demo program payload, built by the OpenPLC Editor (scripts/editor-build.sh). Do not edit.",
        "# Educational prototype, not for controlling real machinery.",
        f"editor_version={editor}",
        f"editor_appimage_sha256={appimage_sha}",
        f"strucpp_version={strucpp}",
        f"program_md5={program_md5(files)}",
        f"program_zip_sha256={sha256(archive)}",
        f"files={len(files)}",
    ]
    lines += [f"{sha256(files[name])}  {name}" for name in sorted(files)]
    return "\n".join(lines) + "\n"


def read_zip(path):
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


def check(out_dir):
    out = Path(out_dir)
    archive = (out / ZIP_NAME).read_bytes()
    text = (out / MANIFEST).read_text()
    files = read_zip(out / ZIP_NAME)
    problems = []
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
    if fields.get("program_zip_sha256") != sha256(archive):
        problems.append("program.zip sha256 differs from MANIFEST.txt")
    if fields.get("program_md5") != program_md5(files):
        problems.append("PROGRAM_MD5 in defines.h differs from MANIFEST.txt")
    listed = {line[66:]: line[:64] for line in text.splitlines() if re.match(r"[0-9a-f]{64}  ", line)}
    if listed != {name: sha256(data) for name, data in files.items()}:
        problems.append("file list in MANIFEST.txt differs from program.zip")
    if build_zip(files) != archive:
        problems.append("program.zip is not in the packed (sorted, fixed-time) form")
    return problems


def variant(src_zip, adds, drops):
    """program.zip bytes: src_zip with NAME=FILE entries added (or replaced) and NAME entries dropped."""
    files = read_zip(src_zip)
    for name in drops:
        if name not in files:
            raise ValueError(f"{name} is not in {src_zip}")
        del files[name]
    for item in adds:
        name, sep, path = item.partition("=")
        if not sep or not name or name.startswith("/") or ".." in name.split("/"):
            raise ValueError(f"--add takes NAME=FILE with a relative NAME, not {item!r}")
        files[name] = Path(path).read_bytes()
    return build_zip(files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--editor", required=True)
    p.add_argument("--appimage-sha", required=True)
    p.add_argument("--strucpp", default="")
    c = sub.add_parser("check")
    c.add_argument("out")
    v = sub.add_parser("variant")
    v.add_argument("src_zip")
    v.add_argument("out_zip")
    v.add_argument("--add", action="append", default=[], metavar="NAME=FILE")
    v.add_argument("--drop", action="append", default=[], metavar="NAME")
    args = parser.parse_args(argv)
    if args.cmd == "variant":
        try:
            archive = variant(args.src_zip, args.add, args.drop)
        except (ValueError, OSError) as exc:
            print(f"payload: {exc}", file=sys.stderr)
            return 1
        Path(args.out_zip).write_bytes(archive)
        print(f"payload: {args.out_zip} ({len(read_zip(args.out_zip))} files)")
        return 0
    if args.cmd == "check":
        problems = check(args.out)
        for line in problems:
            print(f"payload: {line}", file=sys.stderr)
        return 1 if problems else 0
    files = collect(args.src)
    archive = build_zip(files)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / ZIP_NAME).write_bytes(archive)
    (out / MANIFEST).write_text(manifest(files, archive, args.editor, args.appimage_sha, args.strucpp))
    print(f"payload: {out / ZIP_NAME} ({len(files)} files, PROGRAM_MD5 {program_md5(files)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
