# SPDX-License-Identifier: GPL-3.0-only
"""Direct smoke checks for the aports in aports/extra, run on the QNX target after the
built packages are installed (scripts/qnx-aports.sh). Standard library plus the package
under test; prints one line per check and exits non-zero on the first failure.

    python3 tests/apk/smoke.py python3-pyserial|python3-dotenv|python3-pymodbus
"""
import asyncio
import os
import socket
import subprocess
import sys
import tempfile


def ok(what):
    print("smoke ok:", what, flush=True)


def pyserial():
    import serial
    from serial.tools import list_ports

    port = serial.serial_for_url("loop://", timeout=1)
    port.write(b"qnx")
    assert port.read(3) == b"qnx", "loop:// did not echo"
    ok(f"serial {serial.__version__} loop:// echoed 3 bytes")
    found = sorted(p.device for p in list_ports.comports())
    ok(f"serial.tools.list_ports.comports() listed {found}")


def dotenv():
    from dotenv import dotenv_values

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, ".env")
        with open(path, "w", encoding="utf-8") as f:
            f.write('PLC_NAME="tank demo"\nexport CYCLE_MS=20\n')
        assert dotenv_values(path) == {"PLC_NAME": "tank demo", "CYCLE_MS": "20"}
        ok("dotenv_values() parsed 2 keys")
        out = subprocess.run(["dotenv", "-f", path, "get", "CYCLE_MS"],
                             check=True, capture_output=True, text=True).stdout.strip()
        assert out == "20", f"dotenv cli printed {out!r}"
        ok("dotenv cli (dotenv subpackage) read a key")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pymodbus():
    import pymodbus
    from pymodbus.client import AsyncModbusTcpClient
    from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
    from pymodbus.server import ModbusTcpServer

    async def run():
        port = free_port()
        block = ModbusSequentialDataBlock(1, [0] * 16)
        context = ModbusServerContext(devices=ModbusDeviceContext(hr=block), single=True)
        server = ModbusTcpServer(context, address=("127.0.0.1", port))
        task = asyncio.create_task(server.serve_forever())
        await asyncio.sleep(0.3)  # let serve_forever() open the listening socket
        client = AsyncModbusTcpClient("127.0.0.1", port=port)
        for _ in range(50):
            if await client.connect():
                break
            await asyncio.sleep(0.1)
        assert client.connected, "client could not connect"
        assert not (await client.write_registers(1, [300, 800])).isError()
        rr = await client.read_holding_registers(1, count=2)
        assert not rr.isError() and rr.registers == [300, 800], rr
        client.close()
        await server.shutdown()
        task.cancel()

    asyncio.run(run())
    ok(f"pymodbus {pymodbus.__version__} TCP server and client wrote and read 2 holding registers")


CHECKS = {"python3-pyserial": pyserial, "python3-dotenv": dotenv, "python3-pymodbus": pymodbus}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CHECKS:
        sys.exit("usage: smoke.py " + "|".join(CHECKS))
    CHECKS[sys.argv[1]]()
