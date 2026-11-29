# Tank demo, Linux reference runtime (not QNX)

Educational prototype, not for controlling real machinery.

- uname: `Linux 5916fbc6938c 6.8.0-147-generic #147-Ubuntu SMP PREEMPT_DYNAMIC Thu Sep 24 11:33:16 UTC 2026 x86_64 GNU/Linux`
- upstream: `v4.3.2 9fb5e1a29b574806f5aea3a4e78202c7a5d658ee`
- repo: `af110d97e469426e5092d180698fb4e2677d6755`
- generated: 2026-11-29T16:18:34Z
- path: plant.py --io modbus (in the runtime container) -> runtime -> web.py /api/tank (host)

**13/13 checks passed.**

| Check | Result | Detail |
|---|---|---|
| runtime answers /api/version | pass |  |
| payload compiled | pass | SUCCESS |
| runtime status RUNNING | pass | STATUS:RUNNING |
| web.py serves the page | pass |  |
| web: runtime status RUNNING | pass | RUNNING |
| pump starts at the low mark (300): lowest level seen before it starts | pass | 303 |
| level rises while the pump runs; it stops at the high mark (800): highest level seen | pass | 800 |
| stop input set through the page API | pass |  |
| stop input held: pump stays off below the low mark | pass | 243 |
| stop input released through the page API | pass |  |
| pump runs again after release | pass | 264 |
| alarm stays off below the alarm mark (950) | pass |  |
| page screenshots and width checks | pass | exit 0 |

Level trace, one sample per 2 s (time from first sample):

| t | level | pump | stop | alarm |
|---|---|---|---|---|
|   0 s | 356 | True | False | False |
|   2 s | 493 | True | False | False |
|   4 s | 652 | True | False | False |
|   6 s | 800 | False | False | False |
|   8 s | 721 | False | False | False |
|  11 s | 630 | False | False | False |
|  13 s | 540 | False | False | False |
|  15 s | 446 | False | False | False |
|  18 s | 356 | False | False | False |
|  19 s | 328 | True | False | False |
|  22 s | 498 | True | False | False |
|  24 s | 669 | True | False | False |
|  26 s | 800 | False | True | False |
|  29 s | 703 | False | True | False |
|  31 s | 609 | False | True | False |
|  34 s | 507 | False | True | False |
|  36 s | 409 | False | True | False |
|  39 s | 295 | False | True | False |
