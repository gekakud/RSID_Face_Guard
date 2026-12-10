# ITSU display + touch bring-up — WORKING (2026-11-08)

Panel: Sechon (显创) **XC040BHD8685ACT-V1.0** — 4.0" **round** 720x720 IPS, MIPI DSI 4-lane,
driver IC **FL7707** (DCS ID DA/DB/DC = `38 21 1F`, ST7703-family command set), glass marked
`GX040…-30MIF-A1` (RJY/GX family). Touch **CST836U** @ I2C `0x15`, FocalTech-compatible registers.

![touch paint test](test/paint_result.jpg)

## Working configuration
| Item | Setting |
|---|---|
| DSI host | CM5 MIPI1 = `dsi1` (RP1), 4 lanes, RGB888 |
| DSI mode | **non-burst, sync events** (`burst=2`). Burst mode mis-aligns every line on the FL7707 (byte-shifted colours + wrap); sync-pulse also works with `hsa>=8`. |
| Timing | 38 MHz, H: sync 2 / bp 44 / fp 46, V: sync 5 / bp 16 / fp 50 (~59 Hz) |
| Init | FL7707N V5.5 vendor table, **unlock `B9 F1 12 87`** (ST7703 uses `…83` — with that nothing after it applies, screen stays black), `BA` P1 = `0x33` for 4 lanes. Variant B (`initsel=1`, default) matches this glass; variant A is washed out. |
| Reset | GPIO16 → Q6B inverter → `reset-gpios = <&rp1_gpio 16 GPIO_ACTIVE_HIGH>` |
| Backlight | GPIO7 → 30V_EN (MIC2605) as `gpio-backlight` (on/off only). Needs 12V input. |
| Orientation | no DT `rotation`: the panel's native top is the product's top. Wayland (labwc) output transform `normal`. |
| Touch | `edt-ft5x06` with `focaltech,ft6236` on `i2c_csi_dsi0` (RP1 i2c6, GPIO38/39), IRQ GPIO26, reset GPIO17 (inverted → ACTIVE_HIGH), no axis swap/invert: raw coordinates are already in the native (upright) frame (`/dev/input/event1`). |

## Files
- `make_itsu_driver.py` — generates `panel-itsu-st7703.c` from mainline
  `drivers/gpu/drm/panel/panel-sitronix-st7703.c` @ v6.18 (fetch it next to the script):
  adds compatible `itsu,xc040-st7703`, FL7707 init variants, DCS ID + status dumps, tunables.
- `panel-itsu-st7703.c`, `Makefile` — module source, built on the CM5 against the running kernel.
- `itsu-xc040.dts` — overlay (panel + backlight + touch).
- `test/` — framebuffer patterns (`grid.py`, `bands.py h|v`, `targets.py`) and `paint.py` touch demo.

## Build / install (on the CM5)
```sh
make && sudo install -D -m644 panel-itsu-st7703.ko /lib/modules/$(uname -r)/updates/ && sudo depmod -a
dtc -@ -q -I dts -O dtb -o itsu-xc040.dtbo itsu-xc040.dts && sudo cp itsu-xc040.dtbo /boot/firmware/overlays/
echo dtoverlay=itsu-xc040 | sudo tee -a /boot/firmware/config.txt   # once
```
If `make` complains about clock skew, set the CM5 clock first (no NTP without internet).

## Debug / tuning without reboot
- `dmesg | grep ITSU` — panel ID, applied timing, post-enable power mode (`0A=9C` = booster/sleep-out/display-on).
- Module params (0644): `initsel` (0=A, 1=B, 2=ST7703 RGB30), `burst` (0 pulse / 1 burst / 2 events),
  `hsa hbp hfp vsa vbp vfp pclk`, `noinit`. Apply by re-binding the DSI host:
  `echo 1f00130000.dsi > /sys/bus/platform/drivers/drm-rp1-dsi/unbind; echo 1f00130000.dsi > …/bind`
- `echo N > /sys/kernel/debug/panel-itsu-st7703/allpixelson` — force white for N s, then re-init.

## Open items
- Init table is a published FL7707N vendor table for a similar 4" 720x720 glass, not one confirmed for
  XC040BHD8685ACT. Still ask Sechon for the official init (VCOM/gamma/GIP) to avoid long-term
  flicker/retention differences.
- Brightness: backlight is on/off only (fixed 30V). No PWM dimming path in hardware.
- Compositor/app rotation: Wayland/X must honour the panel orientation (or set the transform explicitly).

## Hardware findings for the next spin
- **Backlight**: spec IF=40 mA @ VF≈30 V, but LEDA is a fixed 30 V (U7 MIC2605 voltage mode) with
  25Ω per cathode → current depends on LED Vf. Use U7 in constant-current mode (FB on a cathode sense
  resistor); panel `PWM` (J8-23, FL7707 CABC output) could then drive dimming.
- **J8 pin 1**: ITSU drives `TP_IOVCC` (3.3V) but panel spec pin 30 is `TP_GND`. Verify on the bench.
- Panel VCI/IOVCC absolute max is 3.3V (typ 2.8V); ITSU supplies 3.3V.
- CM5 5V input reads ~4.92V idle and flags under-voltage briefly at boot.

## Sources
- FL7707N V5.5 vendor tables: bouffalolab/bouffalo_sdk `bsp/common/lcd/mipi_dsi/fl7707n_hd395003c30_dsi.c`
  (variant A, documents the `F1 12 87` unlock and `BA` lane encoding), iszyzyzzy/ip
  `screen/driver/fl7707n-init.h` (variant B, the one that matches).
- RP1 DSI timing programming: raspberrypi/linux `drivers/gpu/drm/rp1/rp1-dsi/rp1_dsi_dsi.c`.
