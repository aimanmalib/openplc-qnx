# Security policy

This port is an educational prototype. It is not for controlling real machinery.

## Supported versions

| Version | Supported |
|---|---|
| `main` and the latest `v1.x` tag | yes |
| older tags | no |

Upstream OpenPLC Runtime is pinned in [`UPSTREAM`](../UPSTREAM).

## How to report a problem

- A problem in this port (the patches, `/dev/openplc`, the watchdog, the scripts, the QNX service
  setup): open an issue in this repository with the title "Security contact request". Do not put
  details or an exploit in the issue. I will reply there with a private channel.
- A problem that is not QNX specific belongs to OpenPLC Runtime upstream. Follow the policy of
  [Autonomy-Logic/openplc-runtime](https://github.com/Autonomy-Logic/openplc-runtime).
- A problem in QNX itself goes to BlackBerry QNX, not here.

A fix lands as a commit on `main` with a line in
[`CHANGELOG.md`](../CHANGELOG.md).

## What the port already defends

The service runs without root, as its own user with four QNX abilities
([ADR 0035](decisions/0035-service-without-root.md)). An attack matrix on the target tries 34 things
that another local user, the advisor, or a taken-over runtime must not be able to do. All 34 are
refused and the PLC keeps running ([`results/qnx/serangan.md`](../results/qnx/serangan.md),
[ADR 0041](decisions/0041-attack-matrix.md)). The matrix found two holes in an older build, and both
are fixed: any user could disarm the watchdog, and any user could read the user database.

## Not covered

These are known limits, not bugs to report:

- Modbus TCP has no authentication. Keep the Modbus port on a closed network.
- HTTPS uses a self-signed certificate made at install time.
- A root user on the target can do anything.
- Denial of service is not tested.
- No QNX security policy (`secpol`) is loaded yet. It needs a custom boot image.
