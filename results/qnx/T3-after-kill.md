# T3 end-to-end on the QNX target (QSTI in QEMU), after kill -9 of the REST server

Educational prototype, not for controlling real machinery.

- uname: `QNX qnxqemu 8.0.0 2026/06/05-16:26:03EDT x86pc x86_64`
- upstream: `v4.3.2 9fb5e1a29b574806f5aea3a4e78202c7a5d658ee`
- repo: `d359d5a5162e23ef58a3222d135bacf3e86e993b`
- program MD5: `0a181c286e28035cd8b416dcd1ada085`
- generated: 2026-12-11 03:57:28Z
- result: **21 of 21 steps passed**

| # | Step | Result | Detail |
|---|---|---|---|
| 1 | runtime answers /api/version | PASS | {"version": "v4.3.2"} |
| 2 | log in as the lab admin, JWT issued | PASS | log in as the stored admin: HTTP 200 |
| 3 | upload program.zip | PASS | HTTP 200 {"CompilationStatus": "COMPILING", "ProjectSnapshotWarning": "", "UploadFileFail": ""} |
| 4 | compile on the runtime | PASS | status=SUCCESS exit_code=0 |
| 5 | start, status RUNNING | PASS | STATUS:RUNNING |
| 6 | debug WebSocket: program MD5 matches the payload | PASS | GET_MD5 0a181c286e28035cd8b416dcd1ada085 (payload 0a181c286e28035cd8b416dcd1ada085), byte order little |
| 7 | level below LOW_LEVEL: pump on | PASS | inputs level=150 stop_input=False; want {'pump': True, 'level': 150, 'stop_input': False}; got {'pump': True, 'alarm': False, 'level': 150, 'stop_input': False} |
| 8 | debug WebSocket reads the variables | PASS | GET_LIST {'level': 150, 'stop_input': 0, 'pump': 1, 'alarm': 0, 'low_level': 300, 'high_level': 800, 'alarm_level': 950}, scan counter 746 |
| 9 | level between thresholds: pump stays on | PASS | inputs level=550 stop_input=None; want {'pump': True, 'level': 550}; got {'pump': True, 'alarm': False, 'level': 550, 'stop_input': False} |
| 10 | level above HIGH_LEVEL: pump off | PASS | inputs level=875 stop_input=None; want {'pump': False, 'alarm': False, 'level': 875}; got {'pump': False, 'alarm': False, 'level': 875, 'stop_input': False} |
| 11 | level between thresholds: pump stays off | PASS | inputs level=550 stop_input=None; want {'pump': False, 'level': 550}; got {'pump': False, 'alarm': False, 'level': 550, 'stop_input': False} |
| 12 | level above ALARM_LEVEL: alarm on | PASS | inputs level=975 stop_input=None; want {'alarm': True, 'pump': False, 'level': 975}; got {'pump': False, 'alarm': True, 'level': 975, 'stop_input': False} |
| 13 | stop input set at low level: pump off | PASS | inputs level=150 stop_input=True; want {'pump': False, 'level': 150, 'stop_input': True}; got {'pump': False, 'alarm': False, 'level': 150, 'stop_input': True} |
| 14 | stop input cleared: pump on | PASS | inputs level=None stop_input=False; want {'pump': True, 'stop_input': False}; got {'pump': True, 'alarm': False, 'level': 150, 'stop_input': False} |
| 15 | Modbus write to a spare coil (FC5, read back FC1) | PASS | coil 7 (%QX0.7): set -> True, cleared -> False |
| 16 | debug WebSocket writes LOW_LEVEL | PASS | forced 301, released; reads 301 (initial 300) |
| 17 | stop, status STOPPED | PASS | STATUS:STOPPED |
| 18 | start again, status RUNNING | PASS | STATUS:RUNNING |
| 19 | debug WebSocket after restart: MD5 still matches | PASS | GET_MD5 0a181c286e28035cd8b416dcd1ada085 (payload 0a181c286e28035cd8b416dcd1ada085), byte order little |
| 20 | stop then start begins from the initial state | PASS | LOW_LEVEL before stop 301, after start 300 (initial 300); scan counter before 1000, after 1045 |
| 21 | final stop | PASS | STATUS:STOPPED |

Runtime log, last 12 lines:

```
[2026-12-11 03:57:24] [INFO] [MODBUS_MASTER] Main loop stopped
[2026-12-11 03:57:24] [INFO] [MODBUS_MASTER] Cleanup completed successfully
[2026-12-11 03:57:24] [INFO] Plugin modbus_master cleaned up successfully
[2026-12-11 03:57:24] [INFO] [MODBUS_SLAVE] Plugin cleaned up
[2026-12-11 03:57:24] [INFO] Plugin modbus_slave cleaned up successfully
[2026-12-11 03:57:24] [INFO] [image_tables] cleared all pointers
[2026-12-11 03:57:24] [INFO] [Python loader] Cleaning up 0 Python function block(s)...
[2026-12-11 03:57:24] [INFO] [Python loader] Cleanup complete
[2026-12-11 03:57:24] [INFO] PLC program unloaded successfully
[2026-12-11 03:57:24] [INFO] PLC State: STOPPED
127.0.0.1 - - [11/Dec/2026 03:57:24] "GET /api/status HTTP/1.1" 200 -
127.0.0.1 - - [11/Dec/2026 03:57:24] "GET /api/status HTTP/1.1" 200 -
```
