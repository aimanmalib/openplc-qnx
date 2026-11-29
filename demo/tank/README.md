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

Why the ladder is XML and not an Editor `.ld` file: `docs/decisions/0003-tank-program-sources.md`.
