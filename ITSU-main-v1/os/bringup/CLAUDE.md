# ITSU V1 bring-up: handoff for the next agent

ITSU V1 is a door-access terminal. The custom carrier holds a Raspberry Pi **CM5** (2 GB, 16 GB eMMC,
Wi-Fi) and drives:
- a round 4" 720×720 DSI panel with touch;
- RS485, Wiegand input, a relay, two door inputs and a buzzer;
- a RealSense ID **F450** face camera and an RFID header;
- Gigabit Ethernet with PoE.

This folder holds the OS image prep, the panel driver, the IO test tool, the kiosk UI setup and the
findings. Last worked on 2026-11-08.

- Schematic: `~/Downloads/ATT272098_ITSU V1_Schematic (Assembly).PDF` on the user's Mac (not in git).
- The repo-root `web/` folder is not part of this work: never commit it.

## Where things are
| Path | What |
|---|---|
| [README.md](README.md) | Build the image, flash the eMMC (the Mac's rpiboot path fails; workaround inside), access table |
| [prepare-image.sh](prepare-image.sh), [firstboot/user-data](firstboot/user-data) | Image prep and the cloud-init first boot. All unit config that should survive a reflash goes here |
| [display/](display/README.md) | FL7707 panel driver (generated), DT overlay, touch, test patterns |
| [io/PLAN.md](io/PLAN.md) | **Source of truth for test status**: results table, pin map, test sequence, PoE procedure, findings 1–14 |
| [io/itsu-io](io/itsu-io) | Device-side IO test tool (`/usr/local/bin/itsu-io` on the unit) |
| [io/rounds/](io/rounds/) | Guided hands-on tests shown full-screen on the panel, started by SW1 |
| [io/itsu-powerlog.sh](io/itsu-powerlog.sh) | 0.5 s power logger for the PoE / hand-over tests (running on the unit as a service) |
| [kiosk/](kiosk/README.md) | labwc kiosk, `itsu-kiosk` supervisor, standby screen, face-guard app setup (`configure-face-guard.sh` + `face-guard-itsu.patch`), `itsu-camview` live camera view, `cdp.py` page inspection/screenshots |
| [tools/miniproxy.py](tools/miniproxy.py) | Run on the Mac to give the unit internet over the USB-C link (apt/pip) |

**Results checklist artifact:** https://claude.ai/artifact/W6kbMVgT2XG2dTQMqwnJ3t.
- Its DB collection `results` holds one doc per test ID from PLAN.md, shaped
  `{status: "pass"|"fail"|"skip", note, at}`.
- Update it with the `ArtifactData` tool when a test result changes. Keep PLAN.md and the artifact in step.

## Status (2026-11-12)
- **Pass:** boot, USB-C gadget, display, touch, Wi-Fi AP, BT, power, RS485 loopback, Wiegand loopback,
  power button, buzzer, relay clicks, LEDs, Ethernet (1 Gb/s, after `dtparam=eee=off`).
- **RealSense F450:** works since a bench fix on 2026-11-12 (enumerates, control link, preview).
  Powered and out of reset from boot (`gpio=` lines in config.txt).
- **Fail, hardware:** thermal. No heatsink, idle CM5 at 70–80 °C (finding 8).
- **Kiosk:**
  - Boots straight into the face-guard app (enabled 2026-11-12) and restarts whatever dies.
  - The app is **unprovisioned**, so it denies everything and ignores taps. The live feed shows only in
    the 8 s Init Mode window at each app start, or on demand with `itsu-camview [secs]`.
    Details in [kiosk/README.md](kiosk/README.md#face-guard-app-on-itsu).

## Next steps (in rough priority order)
1. **PoE test.** The user plugs, Claude reads the logs. Procedure in [io/PLAN.md](io/PLAN.md#poe-test).
   - When done, stop the logger: `sudo systemctl disable --now itsu-powerlog`.
2. **Door inputs (door1/door2) are pending.** Round 1 logged no change and round 2 timed out unstarted.
   - Re-run `itsu-io doors` while the user shorts J9-1 / J9-2 to J9-3.
3. **eth-leds:** ask the user what the J3 LEDs do.
   - **eth:** DHCP + internet still need a test through a real router.
4. **Face auth end to end (rsid-app).** Camera, app and feed work. Test tool: [io/rsid_check.py](io/rsid_check.py).
   - Binding the unit to the dashboard server needs internet and a technician QR from the user. Then test a
     face match and the relay.
   - Set the F450 `camera_rotation` once the module is mounted.
   - App follow-ups: a switch for its Wiegand TX (it defaults to GPIO22/23 = 5V_WGND_EN/relay); send
     `kiosk/face-guard-itsu.patch` upstream.
5. **Touch watchdog** (finding 14): offered to the user, not built yet.
   - The CST836U once held a phantom touch for 15+ min. A driver unbind/bind cleared it:
     `D=/sys/bus/i2c/drivers/edt_ft5x06; echo 10-0015 | sudo tee $D/unbind; echo 10-0015 | sudo tee $D/bind`.
6. **Heatsink:** a hardware item for the user.
7. **Still not run:** relay-contacts, rs485-term/ext, wiegand-ext, pwr-12v/usbc/switch, rail-wgnd/rfid,
   backlight-i. Most need the user's meter or external gear.
8. **Production cleanup:**
   - remove `console=serial0` (UART0 drives RS485);
   - drop the bring-up AP and passwordless sudo.
9. **Open question:** the unit rebooted on its own around 17:58 on 2026-11-08. Cause unknown; the journal was
   volatile then and is persistent now. Check `journalctl --list-boots` if it happens again.

## Reaching the unit
- **USB-C gadget (preferred):** `ssh itsu@10.12.194.1`, login `itsu`/`itsu` plus the user's ed25519 key.
  - The Mac gets a 10.12.194.x lease with no gateway, so its internet is untouched.
  - If the Mac has no 10.12.194.x address, the cable is unplugged: ask the user.
- **Wi-Fi AP:** `ITSU-bringup` / `itsu-bringup`, unit at `10.42.0.1`.
- **Ethernet:** DHCP from the LAN.
- **Host key:** it changes on every reflash. Use a throwaway known_hosts:
  `ssh -o UserKnownHostsFile=<scratch>/known_hosts -o StrictHostKeyChecking=accept-new -o BatchMode=yes itsu@10.12.194.1`.
- **GUI commands over ssh need the session environment:**
  - Wayland clients: `XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0`;
  - X/Qt apps: `DISPLAY=:0 QT_QPA_PLATFORM=xcb`.
- **The unit has no internet of its own.** Run `tools/miniproxy.py 10.12.194.x 8888` on the Mac, bound to the
  Mac's USB-link IP only, and point apt/pip at it.

## State on the bring-up unit that is not in the image
- schedutil governor, the usb0 no-gateway drop-in, `eee=off` and Asia/Jerusalem: applied by hand.
  `firstboot/user-data` / `prepare-image.sh` now include them.
- Persistent journal: applied by hand, now also in `user-data`.
- `itsu-powerlog` service enabled, writing `/home/itsu/power-log.txt`.
- **Clock:** set by hand and written to the RTC. There is no RTC battery or time sync, so a power-off
  loses it.
  - There is no `hwclock` binary. Set the RTC from Python with the `RTC_SET_TIME` ioctl on `/dev/rtc0`.
- **Face-guard app:**
  - `~/RSID_Face_Guard`: app checkout and `.venv`, built on Python 3.11 compiled into `/usr/local`;
  - `~/itsu-kiosk/`: copies of the `kiosk/` scripts (`itsu-kiosk`, `kiosk_standby.py`, `camview.py`,
    `itsu-camview` (also linked in /usr/local/bin), `cdp.py`, `configure-face-guard.sh` + patch);
  - the app checkout carries the config/patch changes (`git diff` there), and `app-enabled` is set;
  - camera `gpio=` lines in config.txt and the RealSense udev rule: applied by hand, also in the image files.
- **Heat experiment:** script `~/heat-exp.sh`, data `~/heat-exp.txt`.

## Gotchas (each cost time once)
- **Board pins:**
  - GPIO2/3 are the RS485 enables: never enable the I2C interface (`raspi-config` or cloud-init `rpi: interfaces`).
  - GPIO14/15 (UART0, the serial console) go to the RS485 transceiver, so there is no serial console on ITSU.
- **cloud-init:** never use `rpi: enable_usb_gadget`; it reboots mid first boot.
- **To see the panel from ssh,** use `~/itsu-kiosk/cdp.py shot /tmp/ui.png` (web UI), or
  `camview.py --screenshot`. There is no screenshot tool for the compositor.
- **The face-guard UI's state names are misleading:** `screensaver-basic` = idle, `idle` = camera view.
- **Killing the app within 60 s of its start** makes `itsu-kiosk` hold the standby screen for 2 min.
  That is by design, so wait or restart labwc.
- **SW1 is KEY_POWER:** a press shuts the unit down. Hands-on tests wrap the press in
  `sudo systemd-inhibit --what=handle-power-key --mode=block ...`.
- **`pkill -f foo` over ssh kills the ssh command itself:** use `pkill -f "[f]oo"`.
- **zsh doesn't word-split variables:** a `$SSH_OPTS` string breaks ssh. Wrap ssh in a shell function.
- **`wlr-randr --transform`** takes `normal|90|180|270|flipped*`, not `0`.
- **The UI is slow and hot:**
  - QtWebEngine renders in **software** here; GPU rendering stalls.
  - Animated pages cost ~1.5 cores. The standby screen pauses CSS animations to stay at ~3%.
- **Pi OS's tuned `ondemand` governor** kept the idle CPU at 2.4 GHz: use schedutil (in `user-data`).
- **Orientation:** the panel's native orientation is upright. No DT rotation, no touch swap.
  An earlier `rotation=<90>` was a quarter-turn off.
- **After reloading `g_ether`,** the Mac keeps its old DHCP lease until the link bounces.

## Working with the user
- **Roles:** the user is a hardware engineer at the bench. They do the physical part (plug cables, press
  SW1, measure with a meter, rework the board) and report back in a few words. Claude drives the unit
  over ssh and records results.
- **Commits:**
  - Commit only when asked.
  - Work on a branch; merge or push to `main` only when asked.
  - Update `io/PLAN.md` (results and findings) and the relevant README as part of the work.
- **Writing:** keep the hardware findings precise. Cite schematic refs (U4, C60, R28 …) and measured values.
