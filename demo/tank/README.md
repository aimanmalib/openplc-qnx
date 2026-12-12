# Tank demo program

Educational prototype, not for controlling real machinery.

A simulated tank: a pump fills it, the level is read from `%IW0` (0..1000).

| Signal | Address | Meaning |
|---|---|---|
| `level` | `%IW0` | tank level |
| `stop_input` | `%IX0.3` | stop input (simulated): forces the pump off |
| `pump` | `%QX0.0` | pump running |
| `alarm` | `%QX0.1` | high level alarm |

The pump starts below `LOW_LEVEL` (300) and stops above `HIGH_LEVEL` (800); between the two it keeps its
state. The alarm is on above `ALARM_LEVEL` (950). The cyclic task runs every 20 ms.

Where the I/O comes from (the Editor refuses located I/O with nothing behind it): the PLC polls the plant
simulator as a Modbus TCP server on 127.0.0.1:5020 for `level` and `stop_input`, and its own Modbus
server on port 502 publishes the outputs. Details: `docs/decisions/0004-editor-payload-and-io-producers.md`.

## Files

- `program.json`: names, addresses, thresholds and task interval. Edit this file only.
- `generate.py`: writes the files below. Run `python3 demo/tank/generate.py` after editing
  `program.json`; `--check` reports stale files.
- `st/tank.st`: the program in Structured Text.
- `editor/tank-st/`: an OpenPLC Editor v4 project with the same program. Open the folder in the Editor.
- `editor/tank-ladder.xml`: the same logic as one ladder diagram, in PLCopen XML. Import it in the Editor.

- `payload/program.zip`: the Editor's build of `editor/tank-st/`, the file a Runtime v4 upload takes.
  `payload/MANIFEST.txt` lists the Editor and STruC++ versions and a sha256 per file. Rebuild with
  `scripts/editor-build.sh`; run it on a Linux runtime with `scripts/linux-run-payload.sh`.

## Running the demo

- `tank.toml`: plant rates, ports, `/dev/openplc` paths and page settings. `teks.json`: page text, English and
  Malay. The marks on the page come from `program.json`.
- `plant.py --io modbus`: the simulator. The tank drains at a constant rate and the pump fills it. It serves the
  PLC's inputs on port 5020 and reads the pump from the runtime's Modbus server. Without `--io modbus` it uses
  `/dev/openplc` (the QNX resource manager plugin).
- `web.py --io modbus`: one page on port 8080 with the tank, the pump, the alarm, the runtime state and the
  simulated stop input. Set `OPENPLC_USER` and `OPENPLC_PASSWORD` to show the runtime state.
- The page follows the ISA-101 manner: grey when normal, colour only for an abnormal state. It has a level
  trend, the scan watchdog's state and an alarm list with acknowledgement (ISA-18.2 states, priority shown as
  shape and colour). Which alarms, their priority and the trend span: `tank.toml [hmi]`. Acknowledging changes
  the page only. Design notes: `docs/decisions/0042-isa101-alarm-list-and-trend.md`.
- The plant can also be seen in 3D (a 2D/3D switch above the drawing; 3D on a first visit). `hmi3d.js` draws it
  with three.js from `vendor/` (MIT, rebuilt by `scripts/vendor-three.sh`); the rims and the pump take the alarm
  colour only in an abnormal state. Settings: `tank.toml [hmi3d]`. Without WebGL the page stays 2D. Design notes:
  `docs/decisions/0049-tank-page-3d-view.md`.
- `scripts/linux-tank.py --shots`: runs all of it on the Linux reference runtime and writes
  `results/linux/tank-demo.md`. Design notes: `docs/decisions/0006-tank-demo-plant-and-page.md`.

![Tank page at 1280 px](../../docs/img/tank-1280.png)

Why the ladder is XML and not an Editor `.ld` file: `docs/decisions/0003-tank-program-sources.md`.
