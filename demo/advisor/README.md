# Tank advisor, outside the PLC loop

Educational prototype, not for controlling real machinery.

`advisor.py` is a separate process that explains what the tank is doing, in English and Malay. It
runs as a user that is not root, with no QNX abilities, and only **reads** `/dev/openplc`
(`status`, level `iw/0`, stop input `ix/0.3`, pump `qx/0.0`, alarm `qx/0.1`). The PLC program decides;
the advisor explains. If it stops, hangs or loses the network, the PLC keeps running: nothing in the
scan waits for it (ADR 0031).

- **Rule mode** (always available, no network): sentences from `teks.json`, chosen by the PLC state
  and by the thresholds it reads from the PLC program itself (`../tank/st/tank.st`). It also names
  disagreements, for example "level under the low mark and the pump is off".
- **Model mode** (optional): the same data goes to any chat-completions endpoint. Copy
  `advisor.conf.example` to `advisor.conf`, set the URL and model, and pass the key in the env as
  `LLM_KEY`. Any failure falls back to the rule sentence.

```sh
on -u 1101:1101 python3 advisor.py --count 3      # three looks as an unprivileged user
on -u 1101:1101 python3 advisor.py --probe-write  # expect: refused (EACCES) for pump and stop input
```

Settings: `advisor.toml` (interval, languages, threshold names, model timeout). Text: `teks.json`.
The run on the QNX target, with its log, is `scripts/qnx-advisor.sh` → `results/qnx/advisor.log`.
