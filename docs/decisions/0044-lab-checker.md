# ADR 0044: Lab checker `openplc-ctl check <lab>`: steps in a data file, the checker is the sensor

- Status: accepted
- Date: 2026-12-12
- Extends: ADR 0008 (the codelab is tested on the target), the `qnx_resmgr` design in `plugins/qnx_resmgr/README.md`

## Context

A lecturer who gives the tank codelab to a class has no quick way to see that a student's PLC
program does what the lab asks. Watching the tank page for a few minutes shows that the pump
moves, not that every rule holds (both sides of the hysteresis, the stop input, the alarm). Every
PLC input and output is already a file under `/dev/openplc`, so a program can drive the inputs and
read the outputs without Modbus, a simulator or the web page.

## Decision

1. **`openplc-ctl check <lab> [--lang ms]`** runs `port/qnx/labcheck.py` (Python standard library
   only) on a lab file. `<lab>` is a demo name (`tank` = `demo/tank/check.toml`) or a path to any
   `.toml` lab file, so a lecturer adds a lab without changing the code.
2. **The lab file holds everything that can change**: the device root, how long a step may take
   (`settle_s`) and how often to read (`poll_s`), signal names and their files (`kind` input or
   output), every printed word in English and Malay (`[words.en]`, `[words.ms]`: PASS/FAIL,
   LULUS/GAGAL, hints), and the steps (`set` inputs in the order given, `expect` outputs, a title
   in both languages). The checker refuses a step that sets an output or expects an input.
3. **The checker is the sensor.** For each step it writes the inputs, waits until the status
   file's cycle counter has moved two scans past the last write, then reads the outputs until they
   match or `settle_s` runs out. Two scans mean an output read cannot come from a scan that started
   before the last write. A counter that does not move is its own FAIL ("not scanning").
4. **Another writer is named, not blamed on the program.** After each step the inputs are read
   back; one that no longer holds what the checker wrote ends the step with a FAIL that names the
   plant simulator (`plant.py`). The checker does not stop the simulator itself: that is the
   student's process, and the codelab already shows how to stop it.
5. **Before the steps**: the device exists, the status says `plc=RUNNING`, every signal file is
   there. **After the steps**: the inputs are put back as they were. Exit 0 = every step passed,
   1 = a step or a check before the steps failed, 2 = a bad lab file or arguments.
6. **No timing figures** are printed: the checker reports states (QDL 4.6(i)), and `settle_s` is a
   limit, not a measurement.
7. **The tank lab's steps are tested against the program.** A unit test runs
   `demo/tank/check.toml` through a model of `tank.st` with the thresholds read from
   `demo/tank/program.json` (from either pump state before step 1), and checks that each of four
   wrong programs (no hysteresis, stop ignored, no alarm, alarm at HIGH_LEVEL) fails at least one
   step. A threshold change in `program.json` therefore shows up in the unit tests before a class
   meets it.

## Consequences

- `scripts/qnx-lab-check.sh` records `results/qnx/check-tank.log` on the target: the English and
  Malay runs, a lab file with one wrong expectation (one step not passed with want/got, the rest
  PASS) and the plant simulator writing during a check (the steps not passed name it, then PASS once
  it stops). The two controls are meant to be refused, so the log lists their refused steps as
  "expected, not passed"; FAIL in that log only means the target script found a real fault.
- Writing inputs needs root while `/dev/openplc` is mode 0660; the checker says so when a write is
  refused. The codelab runs it as root, like the other target steps.
- A lab that needs analogue outputs or timed behaviour (a delay timer) needs a new step key; the
  file format leaves room for it, the checker does not have it yet.

## Rollback

Remove the `check` case from `port/qnx/openplc-ctl.sh`; nothing else calls `labcheck.py`.
