# SPDX-License-Identifier: GPL-3.0-only
"""Unit tests for the T3 pieces that run without a runtime: Modbus client and stub, debug frames,
the WebSocket framing, the T3 helpers and the report generator. Fixtures only, no owner data."""
import io
import json
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests" / "e2e"))
sys.path.insert(0, str(REPO / "demo" / "tank"))
import debugws  # noqa: E402
import modbus  # noqa: E402
import t3  # noqa: E402
import t3report  # noqa: E402


class ModbusStubTest(unittest.TestCase):
    def setUp(self):
        self.server = modbus.make_server("127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.client = modbus.Client("127.0.0.1", self.server.server_address[1])

    def tearDown(self):
        self.client.close()
        self.server.shutdown()
        self.server.server_close()

    def test_register_and_bit_round_trip(self):
        self.client.write_register(0, 555)
        self.client.write_coil(3, True)
        self.assertEqual(self.client.read_input_registers(0, 2), [555, 0])
        self.assertEqual(self.client.read_discrete_inputs(0, 4), [False, False, False, True])

    def test_out_of_range_is_a_modbus_exception(self):
        with self.assertRaises(modbus.ModbusError):
            self.client.read_input_registers(7, 2)
        with self.assertRaises(modbus.ModbusError):
            self.client.read_coils(0, 1)  # the stub has no coils (function 1)


class DebugFrameTest(unittest.TestCase):
    def test_websocket_frame_round_trip_is_masked(self):
        wire = debugws.encode_frame("42/api/debug,[]", mask=b"\x01\x02\x03\x04")
        self.assertTrue(wire[1] & 0x80)
        stream = io.BytesIO(wire)
        self.assertEqual(debugws.decode_frame(stream.read), (1, b"42/api/debug,[]"))

    def test_long_frame_uses_extended_length(self):
        text = "x" * 300
        stream = io.BytesIO(debugws.encode_frame(text))
        self.assertEqual(debugws.decode_frame(stream.read)[1].decode(), text)

    def test_commands_match_the_handler_layout(self):
        self.assertEqual(debugws.get_list_command([(0, 5), (0, 300)]), "44 00 02 00 00 05 00 01 2C")
        self.assertEqual(debugws.set_command(0, 2, True, b"\x2d\x01"), "42 00 00 02 01 00 02 2D 01")
        self.assertEqual(debugws.set_command(0, 2, False), "42 00 00 02 00 00 00")

    def test_parse_get_list(self):
        body = struct.pack("<hB", -7, 1)
        reply = bytes([0x44, 0x7E]) + struct.pack(">HIH", 1, 1234, len(body)) + body
        self.assertEqual(debugws.parse_get_list(reply, [2, 1]), (1234, [-7, 1]))
        with self.assertRaises(debugws.DebugError):
            debugws.parse_get_list(reply, [2])
        with self.assertRaises(debugws.DebugError):
            debugws.parse_get_list(bytes([0x44, 0x83]) + bytes(8), [2])

    def test_parse_md5_and_byte_order(self):
        md5 = "0123456789abcdef0123456789abcdef"
        self.assertEqual(debugws.parse_md5(b"\x45\x7e" + md5.encode() + b"\xad\xde"), (md5, "little"))
        self.assertEqual(debugws.parse_md5(b"\x45\x7e" + md5.encode() + b"\xde\xad")[1], "big")
        with self.assertRaises(debugws.DebugError):
            debugws.parse_md5(b"\x45\x83")

    def test_check_set(self):
        debugws.check_set(bytes([0x42, 0x7E]))
        with self.assertRaises(debugws.DebugError):
            debugws.check_set(bytes([0x42, 0x82]))


def fixture_payload(folder, qx_bits=8):
    path = Path(folder) / "program.zip"
    leaves = [{"arrayIdx": 0, "elemIdx": i, "path": f"PROG0.{n}", "type": t, "size": s}
              for i, (n, t, s) in enumerate([("A", "INT", 2), ("B_FLAG", "BOOL", 1)])]
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("debug-map.json", json.dumps({"md5": "f" * 32, "leaves": leaves}))
        zf.writestr("conf/modbus_slave.json", json.dumps({"buffer_mapping": {"coils": {"qx_bits": qx_bits}}}))
    return path


class T3HelperTest(unittest.TestCase):
    def test_bit_index(self):
        self.assertEqual(t3.bit_index("%QX0.1"), 1)
        self.assertEqual(t3.bit_index("%IX1.3"), 11)
        self.assertEqual(t3.bit_index("%IW4"), 4)
        with self.assertRaises(ValueError):
            t3.bit_index("%QD0")

    def test_levels_fall_in_each_band(self):
        th = {"LOW_LEVEL": {"value": 100}, "HIGH_LEVEL": {"value": 500}, "ALARM_LEVEL": {"value": 900}}
        lv = t3.test_levels(th)
        self.assertLess(lv["low"], 100)
        self.assertTrue(100 < lv["between"] < 500 < lv["high"] < 900 < lv["alarm"] <= 1000)

    def test_payload_lookups(self):
        with tempfile.TemporaryDirectory() as tmp:
            zp = fixture_payload(tmp)
            self.assertEqual(t3.debug_refs(zp, ["a", "b_flag"]), {"a": (0, 0, 2), "b_flag": (0, 1, 1)})
            self.assertEqual(t3.payload_md5(zp), "f" * 32)
            self.assertEqual(t3.spare_coil(zp, {0, 1}), 7)
            self.assertIsNone(t3.spare_coil(fixture_payload(tmp, qx_bits=2), {0, 1}))

    def test_hostport(self):
        self.assertEqual(t3.hostport("127.0.0.1:502"), ("127.0.0.1", 502))


class T3ReportTest(unittest.TestCase):
    def render(self, steps, log=()):
        return t3report.render({"payload_md5": "abc", "steps": steps}, "T3 test", "Linux x", "v1 sha", "r",
                               "2026-01-01 00:00:00Z", log)

    def test_all_passed(self):
        out = self.render([{"id": 1, "step": "a", "ok": True, "detail": "d|e"}], ["log line"])
        self.assertIn("**1 of 1 steps passed**\n", out)
        self.assertIn("| 1 | a | PASS | d\\|e |", out)
        self.assertIn("Educational prototype, not for controlling real machinery.", out)
        self.assertIn("```\nlog line\n```", out)

    def test_failure_is_flagged(self):
        out = self.render([{"id": 1, "step": "a", "ok": True, "detail": ""},
                           {"id": 2, "step": "b", "ok": False, "detail": "x" * 500}])
        self.assertIn("**1 of 2 steps passed** (see FAIL rows)", out)
        self.assertIn("| 2 | b | FAIL | " + "x" * (t3report.DETAIL_MAX - 1) + "… |", out)

    def test_no_steps_is_not_a_pass(self):
        self.assertIn("(see FAIL rows)", self.render([]))


if __name__ == "__main__":
    unittest.main()
