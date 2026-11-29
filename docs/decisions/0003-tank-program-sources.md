# ADR 0003: Tank program sources and the ladder diagram format

- Status: accepted
- Date: 2026-11-29

## Context

The plan asks for the tank demo program as Structured Text and as an OpenPLC Editor project with one
ladder diagram. The Editor (v4.3.x) stores a ladder POU as a `.ld` file: a declaration block followed by
the full React Flow canvas state (node positions, handle coordinates, viewport). A three-rung fixture in
the Editor's own tests is about 175 KB. Writing that by hand, without the Editor, would be guessing at an
internal format. The plan allows shipping ST only if the ladder cannot be produced correctly without a GUI.

The Editor also imports PLCopen TC6 XML ("old editor" dialect): contacts, coils, blocks and variables are
read from the `<LD>` body, rungs are recovered by connectivity and every rung is laid out again by the
Editor (`xml-parser/language/ladder-xml.ts`, tag `v4.3.5`). That is a documented interchange format.

## Decision

- One source: `demo/tank/program.json` holds names, I/O addresses, task interval and thresholds.
  `demo/tank/generate.py` (stdlib) writes every other file; `--check` fails when one is stale.
- `demo/tank/st/tank.st`: the program in IEC 61131-3 form (`name AT %loc : TYPE`).
- `demo/tank/editor/tank-st/`: an Editor v4 project folder (`project.json`, `devices/`,
  `pous/programs/tank.st`) with the same program as an ST POU, declarations in the form the Editor writes
  (`name : TYPE AT %loc`). Target board `OpenPLC Runtime v4`.
- `demo/tank/editor/tank-ladder.xml`: the same logic as one ladder diagram (four rungs: `LT`/`GT` blocks
  into coils, then a seal-in rung with negated contacts), imported in the Editor with PLCopen XML import.
- `tests/unit/test_tank_program.py` runs both versions against a reference model of the PRD logic over a
  fill/drain/stop sweep: the ST body as a tiny interpreter, the ladder XML with a power-flow evaluator.

## Consequences

- The ladder is checked for logic here, not for how the Editor draws it. Slice P2b opens both projects in
  the Editor AppImage, builds the payload and records the Editor version; if the import needs changes,
  they go into the generator, not into hand-edited output.
- Thresholds are initial values of program variables. Changing them means editing `program.json` and
  regenerating; nothing else in the repository holds the numbers.

## Rollback

Delete `demo/tank/editor/tank-ladder.xml` and the ladder test, and ship the ST program only, as the plan
allows.
