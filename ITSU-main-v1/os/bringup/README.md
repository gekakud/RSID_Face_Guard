# ITSU V1 bring-up image

**Picking this up? Start with [CLAUDE.md](CLAUDE.md):** current status, next steps, how to reach
the unit, and the gotchas found so far.

| Area | Folder | State (2026-11-08) |
|---|---|---|
| Display + touch | [display/](display/README.md) | working: FL7707 round 720x720, CST836U touch, native orientation |
| IO | [io/](io/PLAN.md) | `itsu-io` tool, test plan, results, guided panel rounds |
| Kiosk UI | [kiosk/](kiosk/README.md) | boots straight into the face-guard app with the RealSense on; restarts whatever dies. `itsu-camview` shows the live camera. |

Raspberry Pi OS Lite 64-bit (Trixie) + cloud-init first boot that gives access
without a serial console (GPIO14/15 go to the RS485 transceiver on this board).

| Path | Address | Credentials |
|---|---|---|
| Wi-Fi AP `ITSU-bringup` | unit `10.42.0.1` | PSK `itsu-bringup` |
| USB-C Ethernet gadget | unit `10.12.194.1` (Mac gets DHCP: address only, no gateway/DNS) | |
| Ethernet | DHCP from your LAN, `itsu.local` | |
| SSH | `ssh itsu@10.42.0.1` | `itsu` / `itsu` + ed25519 key |

## Build the image (macOS)
```sh
curl -LO https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-10-06/2026-10-06-raspios-trixie-arm64-lite.img.xz
xz -dk 2026-10-06-raspios-trixie-arm64-lite.img.xz
./prepare-image.sh 2026-10-06-raspios-trixie-arm64-lite.img   # COUNTRY=IL default
```

## Flash the eMMC
The unit's USB-C (USB1) is the CM5 USB2 port and SW2 pulls nRPIBOOT.

**From Linux (or a Mac where it works):** hold SW2 while powering, then
`rpiboot -d mass-storage-gadget64`; the eMMC shows up as a disk; write the image.

**From the M1 Mac Studio this does NOT work** (2026-11-08): the 29 MB
mass-storage-gadget transfer always stalls (tested both carriers, every port,
12V, Apple cable, older usbboot/libusb). Small transfers (`recovery5`) work.
Route that worked, using the CM5 IO board:

1. Write the prepared image to a USB stick with Raspberry Pi Imager
   ("Use custom", skip OS customisation). macOS blocks raw `dd` from the terminal.
2. If the eMMC already has an OS, set BOOT_ORDER USB-first: build a `recovery5`
   dir with `BOOT_ORDER=0xf614` (usbboot repo's `tools/update-pieeprom.sh`), fit J2 nRPIBOOT,
   `rpiboot -d <dir>`.
3. Remove J2, stick in the IO board, power on -> boots the stick (AP + USB gadget).
4. `zstd -T0 -c image.img | ssh itsu@10.12.194.1 'zstd -dc | sudo dd of=/dev/mmcblk0 bs=4M conv=fsync iflag=fullblock'`,
   then compare `sha256sum` of `head -c <image size> /dev/mmcblk0` with the image.
5. Restore `BOOT_ORDER=0xf461`: build pieeprom with the same bootloader version
   that is on the CM5 and `sudo rpi-eeprom-update -d -f pieeprom.bin` (the OS's
   bundled bootloader is older; downgrade is refused).

Serial console (`enable_uart=1`, `dtparam=uart0_console`) is on CM5 IO board J8
pins 6 (GND) / 8 (TX) / 10 (RX). On the ITSU board those pins feed the RS485
transceiver, so there use the USB-C gadget or the AP instead.

## Notes
- `config.txt [cm5]` is switched to `dtoverlay=dwc2,dr_mode=peripheral` (stock is host).
- Don't use cloud-init `rpi: enable_usb_gadget` (reboots mid first boot) or
  `rpi: interfaces: i2c` (GPIO2/3 are RS485 RX/TX enables here).
- First-boot log: `/var/log/cloud-init-output.log`.
- `dtparam=eee=off`: with Energy-Efficient Ethernet on, the gigabit link flaps (IO plan, finding 12).
- The USB-C DHCP sends no router/DNS (`dnsmasq-shared.d` drop-in), so a host never routes its internet through the unit.
