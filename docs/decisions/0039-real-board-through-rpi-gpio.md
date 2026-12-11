# ADR 0039: A real board goes through the stock `rpi_gpio` resource manager

- Status: accepted (the plan; no board run yet)
- Date: 2026-12-11
- Extends: ADR 0014 (`/dev/openplc`, one file per point) and the tank demo signals in `demo/tank/tank.toml`

## Context

Every run so far is on the QNX 8.0 Quick Start Target Image (QSTI) for QEMU, x86_64. A Raspberry Pi 4 with
a real LED and a real push button would show the PLC driving hardware. Before anyone buys a board I checked
whether the QNX image for the Pi has a GPIO driver at all, from public sources only (11 Dec 2026):

- The QNX Everywhere Hardware Interfacing Guide, "GPIO and Python on QNX", says the GPIO resource manager
  `rpi_gpio` runs on the Pi quick start image, next to `i2c-bcm2711` and `spi-bcm2711`. Python scripts use
  it through `import rpi_gpio as GPIO` (`setup`, `output`, `input`, `add_event_detect`, pull-up/down).
- `qnx/Raspberry-Pi-Hardware-Component-Samples` (Apache-2.0) says its samples were tested on a Pi 4B with
  the QNX 8.0 quick start image. Its C client `common/rpi_gpio/rpi_gpio.c` opens `/dev/gpio/msg` and talks
  with `MsgSend`; the `led-button` sample wires an LED to GPIO 16 and a button to GPIO 20.
- `qnx/bsp_raspberrypi-bcm2711-rpi4` (Apache-2.0) has `src/hardware/support/bcm2711/gpio`, a register-level
  get/set utility, which is a debug tool and not what a service should use.
- The QSTI guide asks for a Pi 4 with 8 GB of RAM and a microSD card of at least 32 GB, and the image comes
  as the QNX Software Center package `com.qnx.qnx800.quickstart.rpi4`, which needs the owner's own myQNX
  login (QDL 4.6(l)).

So the GPIO path exists and is the documented one. Nothing here is measured on a board yet.

## Decision

- No GPIO code goes into the PLC runtime or into the `qnx_resmgr` plugin. A small bridge process outside
  the scan loop copies between `/dev/openplc` and `rpi_gpio`, the same way the advisor (ADR 0031) reads the
  device from outside: the PLC never waits on a GPIO call.
- The mapping is data, not code: a `[gpio]` table in `demo/tank/tank.toml` names the devfs file, the BCM pin,
  the direction and `active_low`. First mapping, from the QNX sample wiring:
  - `pump` (`qx/0.0`) -> GPIO 16 (pin 36), output, LED through a 330 ohm resistor to ground.
  - `stop_input` (`ix/0.3`) -> GPIO 20 (pin 38), input with pull-up, button to ground, `active_low = true`,
    so pressing the button stops the pump through the program's own `NOT stop_input` rung.
  - `alarm` (`qx/0.1`) -> GPIO 21 (pin 40), optional second LED.
- The bridge uses the Python `rpi_gpio` module that the image ships. It is not vendored or copied here
  (its aports recipe is under the QNX non-commercial licence).
- The runtime builds on the board itself with `install-qnx.sh` (aarch64), like on the QEMU guest. Results
  go to `results/qnx/rpi-gpio.log` with the `uname -a` header, PASS/FAIL only, no timings (QDL 4.6(i)).
- README "Tested on" names the board only after that log exists.

## Consequences

- The board is the owner's choice and purchase; the parts list and steps are on the owner's card. If no
  board is ready by 14 Dec 12:00 MYT, the board part is skipped and README keeps "Tested only on the QSTI
  for QEMU, x86_64."
- Risk: whether the Pi image has the compiler that `install-qnx.sh` needs is not confirmed from public
  pages. If it does not, the fallback is a cross-build on the owner's laptop, recorded in a new ADR.
