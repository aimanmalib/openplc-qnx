# SPDX-License-Identifier: GPL-3.0-only
"""Direct smoke checks for the aports in aports/extra, run on the QNX target after the
built packages are installed (scripts/qnx-aports.sh). Standard library plus the package
under test; prints one line per check and exits non-zero on the first failure.

    python3 tests/apk/smoke.py python3-pyserial|python3-dotenv|python3-pymodbus|openplc-runtime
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


def openplc_runtime():
    prefix = "/usr/lib/openplc-runtime"
    for rel in ("build/plc_main", "scripts/compile.sh", "webserver/app.py",
                "core/strucpp_runtime/runtime_v4_entry.cpp", "requirements.txt"):
        assert os.path.isfile(os.path.join(prefix, rel)), f"{rel} is missing"
    assert os.access(os.path.join(prefix, "build/plc_main"), os.X_OK), "plc_main is not executable"
    ok("plc_main, compile.sh, the REST server and the core sources are installed")
    deps = subprocess.run(["ldd", os.path.join(prefix, "build/plc_main")],
                          capture_output=True, text=True)
    assert deps.returncode == 0 and "not found" not in deps.stdout + deps.stderr, deps.stdout + deps.stderr
    ok(f"ldd resolved the {len(deps.stdout.splitlines())} lines of plc_main's libraries")
    env = dict(os.environ, PYTHONPATH=os.path.join(prefix, "qnx"))
    sel = subprocess.run([sys.executable, "-c", "import selectors; print(selectors.DefaultSelector.__name__)"],
                         check=True, capture_output=True, text=True, env=env).stdout.strip()
    assert sel == "PollSelector", f"default selector is {sel}"
    ok("the launcher's PYTHONPATH makes poll the default selector")
    use = subprocess.run(["openplc-runtime"], capture_output=True, text=True)
    assert use.returncode == 2 and "setup|run" in use.stderr, (use.returncode, use.stderr)
    ok("openplc-runtime without a command prints its usage (exit 2)")
    if os.getuid() != 0:
        user = subprocess.run(["openplc-runtime", "run"], capture_output=True, text=True)
        assert user.returncode == 1 and "run as root" in user.stderr, (user.returncode, user.stderr)
        ok("openplc-runtime run refuses a user other than root (exit 1)")


CHECKS = {"python3-pyserial": pyserial, "python3-dotenv": dotenv, "python3-pymodbus": pymodbus,
          "openplc-runtime": openplc_runtime}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CHECKS:
        sys.exit("usage: smoke.py " + "|".join(CHECKS))
    CHECKS[sys.argv[1]]()
