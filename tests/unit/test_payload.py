# SPDX-License-Identifier: GPL-3.0-only
"""scripts/payload.py (pack + check of the Editor build output) and the upload helpers of
scripts/runtime-check.py."""
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), REPO / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


payload = load("payload")
runtime_check = load("runtime-check")

DEFINES = b'#pragma once\n#define PROGRAM_MD5 "0123456789abcdef0123456789abcdef"\n'


def fake_build(root):
    root = Path(root)
    (root / "conf").mkdir(parents=True)
    (root / "defines.h").write_bytes(DEFINES)
    (root / "generated.hpp").write_text("// generated\n")
    (root / "conf" / "modbus_slave.json").write_text("{}\n")
    return root


class PackTest(unittest.TestCase):
    def pack(self, src, out):
        self.assertEqual(payload.main(["pack", str(src), str(out), "--editor", "9.9.9",
                                       "--appimage-sha", "ab" * 32, "--strucpp", "0.0.1"]), 0)

    def test_pack_is_deterministic_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fake_build(Path(tmp) / "src")
            self.pack(src, Path(tmp) / "a")
            self.pack(src, Path(tmp) / "b")
            a = (Path(tmp) / "a" / "program.zip").read_bytes()
            self.assertEqual(a, (Path(tmp) / "b" / "program.zip").read_bytes())
            self.assertEqual(payload.check(Path(tmp) / "a"), [])
            names = zipfile.ZipFile(io.BytesIO(a)).namelist()
            self.assertEqual(names, ["conf/modbus_slave.json", "defines.h", "generated.hpp"])
            manifest = (Path(tmp) / "a" / "MANIFEST.txt").read_text()
            self.assertIn("program_md5=0123456789abcdef0123456789abcdef", manifest)
            self.assertIn("editor_version=9.9.9", manifest)

    def test_check_finds_a_changed_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fake_build(Path(tmp) / "src")
            out = Path(tmp) / "out"
            self.pack(src, out)
            files = payload.read_zip(out / "program.zip")
            files["generated.hpp"] = b"// edited by hand\n"
            (out / "program.zip").write_bytes(payload.build_zip(files))
            problems = payload.check(out)
            self.assertTrue(any("sha256" in p for p in problems), problems)
            self.assertTrue(any("file list" in p for p in problems), problems)

    def test_rejects_a_folder_that_is_not_a_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                payload.collect(tmp)

    def test_committed_tank_payload_is_consistent(self):
        self.assertEqual(payload.check(REPO / "demo" / "tank" / "payload"), [])


class VariantTest(unittest.TestCase):
    def test_adds_and_drops_entries_in_packed_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "program.zip"
            src.write_bytes(payload.build_zip({"defines.h": DEFINES, "conf/modbus_master.json": b"[]"}))
            conf = Path(tmp) / "qnx_resmgr.json"
            conf.write_text('{"ix_bytes": 1}\n')
            out = Path(tmp) / "out.zip"
            rc = payload.main(["variant", str(src), str(out), "--add", f"conf/qnx_resmgr.json={conf}",
                               "--drop", "conf/modbus_master.json"])
            self.assertEqual(rc, 0)
            files = payload.read_zip(out)
            self.assertEqual(sorted(files), ["conf/qnx_resmgr.json", "defines.h"])
            self.assertEqual(files["conf/qnx_resmgr.json"], conf.read_bytes())
            self.assertEqual(payload.build_zip(files), out.read_bytes())

    def test_refuses_unknown_drop_and_unsafe_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "program.zip"
            src.write_bytes(payload.build_zip({"defines.h": DEFINES}))
            out = str(Path(tmp) / "out.zip")
            self.assertEqual(payload.main(["variant", str(src), out, "--drop", "conf/x.json"]), 1)
            self.assertEqual(payload.main(["variant", str(src), out, "--add", f"../x={src}"]), 1)
            self.assertFalse(Path(out).exists())


class UploadHelpersTest(unittest.TestCase):
    def test_zip_payload_reads_a_file_or_zips_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = fake_build(Path(tmp) / "src")
            names = zipfile.ZipFile(io.BytesIO(runtime_check.zip_payload(src))).namelist()
            self.assertEqual(sorted(names), ["conf/modbus_slave.json", "defines.h", "generated.hpp"])
            blob = Path(tmp) / "program.zip"
            blob.write_bytes(b"PK-bytes")
            self.assertEqual(runtime_check.zip_payload(blob), b"PK-bytes")

    def test_multipart_body_carries_the_file(self):
        body, ctype = runtime_check.multipart("file", "program.zip", b"\x00zip\xff")
        boundary = ctype.split("boundary=", 1)[1]
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="file"; filename="program.zip"', body)
        self.assertIn(b"\r\n\r\n\x00zip\xff\r\n--" + boundary.encode() + b"--\r\n", body)


if __name__ == "__main__":
    unittest.main()
