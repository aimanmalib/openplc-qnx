# ADR 0056: what `_NTO_CHF_FIXED_PRIORITY` does, checked on the target

- Status: accepted
- Date: 2026-12-12

## Context

The `/dev/openplc` service channel is created with `_NTO_CHF_FIXED_PRIORITY` (ADR 0014), and ADR 0045
raised its thread to a fixed 20 after a CPU hog starved it at 10. Both decisions rest on what the flag
does: the receiving thread keeps its own priority instead of taking the client's. Until now that came
from the QNX documentation only, and the resource manager skill in `docs/upstream/` said so ("not
measured here"). The kit's gate flags such sentences as claims that a machine could close.

## Decision

`port/qnx/tests/fixed_priority.c` checks it on the QSTI, as the login user, with no OpenPLC
running:

- One process, two channels: one created with `0`, one with `_NTO_CHF_FIXED_PRIORITY`. Each is served
  by a `SCHED_RR` thread at the server priority.
- A client thread at a higher and then a lower priority sends one message to each. The server reads
  its own current priority (`SchedGet`, `sched_curpriority`) while it holds the message and replies
  with it.
- The plain channel is the control: the server must take the client's priority, up and down, or the
  test could not see inheritance at all. On the fixed channel it must stay at its own.

`scripts/qnx-fixed-priority.sh` runs it twice: the test defaults (server 10, clients 30 and 5) and
the shipped layout read from the repository (server at `service_priority` from `qnx_resmgr.json`,
clients at the tank observer's 30 and the CPU hog's 12 from `demo/tank/tests/cpu-hog.sh`). It stops
before the run if `qnx_resmgr_dev.c` no longer creates its channel with the flag.
`results/qnx/fixed-priority.log`: 8 of 8. Priorities only, no times.

The skill now states the result. `tests/unit/test_fixed_priority.py` keeps the plugin source, the
log and the skill sentence in step, and fails when `service_priority` changes without a new run.

## What the run adds

Inheritance also goes down. On a plain channel a priority-12 client moved the server thread to 12,
level with the hog. So the flag protects the service from low-priority clients as well as stopping
high-priority clients from lifting it above the PLC threads.

## Not done

The check uses its own channels, not the running plugin's. Sampling the plugin's thread while it
holds a message would need the request to stay in the thread long enough for `pidin` to see it; the
source check plus the same flag in a standalone program was judged enough.

## Undo

Revert the commits; the plugin is not changed by this ADR.
