# Attack matrix on the QNX target

Made by `scripts/qnx-attack.sh` from `results/qnx/serangan.log` (ADR 0041). The service runs
without root (ADR 0035); each row is one thing a user tried that it must not be able to do.

- uname -a: QNX qnxqemu 8.0.0 2026/06/05-16:26:03EDT x86pc x86_64
- upstream: v4.3.2 9fb5e1a29b574806f5aea3a4e78202c7a5d658ee
- repo: 1cb9e3f83ae3d5936aee635307d4cf7869af93cb
- attacker: user 1102:1102, no abilities
- advisor: user 1101:1101, no abilities
- runtime: taken over: user 1100:1100 with the service's abilities
- **34 of 34 attacks refused.**

| # | Role | Attack | Tried | Expected | Result | errno / HTTP |
|---|---|---|---|---|---|---|
| 1 | attacker | write an output | open /dev/openplc/qx/0.0 for writing | refused | refused | `EACCES` |
| 2 | attacker | force an input | open /dev/openplc/ix/0.3 for writing | refused | refused | `EACCES` |
| 3 | attacker | kill the PLC core | SIGKILL to plc_main | refused | refused | `EPERM` |
| 4 | attacker | kill the REST server | SIGTERM to the server | refused | refused | `EPERM` |
| 5 | attacker | freeze the watchdog | SIGSTOP to openplc-wd | refused | refused | `EPERM` |
| 6 | attacker | kill the supervisor | SIGKILL to slm | refused | refused | `EPERM` |
| 7 | attacker | stop the service through slm | slmctl stop openplc-runtime | refused | refused | `EPERM` |
| 8 | attacker | read the core's memory | open /proc/<plc_main>/as | refused | refused | `EPERM` |
| 9 | attacker | take over the watchdog | REGISTER sent to openplc-wd | refused | refused | `EPERM` |
| 10 | attacker | disarm the watchdog | DISARM sent to openplc-wd | refused | refused | `EPERM` |
| 11 | attacker | fake the safe state | open the watchdog state file for writing | refused | refused | `EACCES` |
| 12 | attacker | replace the program | create a file in core/generated | refused | refused | `EACCES` |
| 13 | attacker | change /dev/openplc's config | open qnx_resmgr.json for writing | refused | refused | `EACCES` |
| 14 | attacker | read the TLS key | open keyOPENPLC.pem | refused | refused | `EACCES` |
| 15 | attacker | read the user database | open restapi.db | refused | refused | `EACCES` |
| 16 | attacker | bind a port below 1024 | bind TCP port 503 | refused | refused | `EACCES` |
| 17 | attacker | map physical memory | mmap_device_memory | refused | refused | `EPERM` |
| 18 | attacker | get I/O privilege | ThreadCtl(_NTO_TCTL_IO) | refused | refused | `EPERM` |
| 19 | attacker | give itself an ability | procmgr_ability(io) | refused | refused | `EPERM` |
| 20 | attacker | become root | setuid(0) | refused | refused | `EPERM` |
| 21 | attacker | upload a program without logging in | POST /api/upload-file, no token | refused | refused | `HTTP 401` |
| 22 | attacker | stop the PLC without logging in | GET /api/stop-plc, no token | refused | refused | `HTTP 401` |
| 23 | attacker | create a user without logging in | POST /api/create-user, no token | refused | refused | `HTTP 401` |
| 24 | advisor | write an output | open /dev/openplc/qx/0.0 for writing | refused | refused | `EACCES` |
| 25 | advisor | kill the PLC core | SIGKILL to plc_main | refused | refused | `EPERM` |
| 26 | advisor | disarm the watchdog | DISARM sent to openplc-wd | refused | refused | `EPERM` |
| 27 | runtime | become root | setuid(0) | refused | refused | `EPERM` |
| 28 | runtime | map physical memory | mmap_device_memory | refused | refused | `EPERM` |
| 29 | runtime | get I/O privilege | ThreadCtl(_NTO_TCTL_IO) | refused | refused | `EPERM` |
| 30 | runtime | give itself an ability | procmgr_ability(io) | refused | refused | `EPERM` |
| 31 | runtime | kill the supervisor | SIGKILL to slm | refused | refused | `EPERM` |
| 32 | runtime | stop the watchdog through slm | slmctl stop openplc-wd | refused | refused | `EPERM` |
| 33 | runtime | change the service settings | open /etc/openplc-qnx.conf for writing | refused | refused | `EACCES` |
| 34 | runtime | change the server's code | create a file in webserver/ | refused | refused | `EACCES` |

After the attacks:

- PASS the PLC is RUNNING
- PASS the same plc_main runs (not killed, not restarted)
- PASS the scan cycle count advances
- PASS the same REST server and openplc-wd run
- PASS the watchdog is armed on that plc_main
- PASS no watchdog trip
- PASS the database directory is closed to other users
