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

## Files

- `program.json`: names, addresses, thresholds and task interval. Edit this file only.
- `generate.py`: writes the files below. Run `python3 demo/tank/generate.py` after editing
  `program.json`; `--check` reports stale files.
- `st/tank.st`: the program in Structured Text.
- `editor/tank-st/`: an OpenPLC Editor v4 project with the same program. Open the folder in the Editor.
- `editor/tank-ladder.xml`: the same logic as one ladder diagram, in PLCopen XML. Import it in the Editor.

Why the ladder is XML and not an Editor `.ld` file: `docs/decisions/0003-tank-program-sources.md`.
