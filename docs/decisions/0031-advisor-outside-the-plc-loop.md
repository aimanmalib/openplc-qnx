# ADR 0031: A tank advisor outside the PLC loop, that can only read

- Status: accepted
- Date: 2026-12-11

## Context

Judges round 3 asked for an advisor that explains the plant to an operator, under the criterion
"Innovation & AI Creativity", without putting anything uncertain inside the control loop. A PLC scan
must not wait on a network call, and nothing that guesses may drive an output. QNX gives two tools
for that: a process boundary, and a resource manager (`/dev/openplc`, ADR 0014) whose files carry
ordinary owner and mode bits, with writes to outputs refused in `io_open` even for root.

## Decision

- **A separate process.** `demo/advisor/advisor.py` (stdlib only) reads `status`, `iw/0`, `ix/0.3`,
  `qx/0.0` and `qx/0.1` every `interval_s` seconds and prints one sentence in English and one in Malay.
  It is not a runtime plugin and the runtime does not know it exists.
- **Not root, no abilities, read-only.** It runs as `OPENPLC_ADVISOR_ID` (`port/qnx/openplc-qnx.conf`)
  with `on -u` and no `-A` option. For the run, `scripts/qnx-advisor.sh` uploads the tank program with
  `/dev/openplc` at `OPENPLC_ADVISOR_DEVFS_MODE` (`0664`): any user may read, only the owner (root) may
  write inputs, and outputs stay unwritable for everyone. Opening the pump output for writing is
  `EACCES` from `io_open`; opening the stop input is `EACCES` from the mode bits. The script uploads the
  usual `0660` bundle again at the end.
- **Rules first.** The rule mode picks a sentence from `demo/advisor/teks.json` by the PLC state and
  by the thresholds it reads from the PLC program itself (`demo/tank/st/tank.st`, names in
  `advisor.toml`), so the advisor and the program cannot disagree about the marks. It also names
  disagreements between the program's intent and the outputs it sees (for example "level under the
  low mark and the pump is off"). It needs no network and always works.
- **Model mode is optional and replaceable.** Any endpoint that speaks the chat-completions JSON
  shape. URL and model come from `advisor.conf` (not tracked; `advisor.conf.example` has a placeholder)
  or the env `LLM_URL` / `LLM_MODEL`; the key only from the env `LLM_KEY`. The prompt sends the same
  snapshot and the rule sentence, and asks for two short sentences without invented values. Any
  failure (no network, HTTP error, timeout, an answer with no text) prints the class of the failure and
  keeps the rule sentence; the URL and the key are never printed. `qnx-advisor.sh` passes the three
  values to the target on the SSH stdin of the root shell, so they are not on a command line, a disk
  file or in the log.

## Evidence

`scripts/qnx-advisor.sh` → `results/qnx/advisor.log` (standard QNX header). Cases, each PASS/FAIL: the
advisor runs as the advisor user; rule sentences in both languages with `plc=RUNNING`; both write opens
refused with `EACCES`; model mode answers in both languages without the key in the output; with an
endpoint that does not answer, the rule sentence stands; the advisor stopped with `SIGSTOP` and then
killed with `SIGKILL` while the PLC scan counter keeps growing and the state stays `RUNNING`. No timing
figures. Host tests: `tests/unit/test_advisor.py` (no network; the endpoint is faked).

## Consequences

- The advisor can be wrong without harm: it has no write path to the plant. The program stays the only
  writer of outputs.
- The next step (P17) shows the advisor in the codelab, the tank page and the video.
- Undo: delete `demo/advisor/`, the script, the test, the two settings and the log. Nothing on the
  target stays changed after the script (the usual bundle is uploaded again).
- Educational prototype, not for controlling real machinery.
