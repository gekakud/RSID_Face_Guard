# ITSU V1 IO bring-up plan

Device-side tool: `itsu-io` (this folder; installed at `/usr/local/bin/itsu-io` on the CM5).
Run any test from the Mac with `ssh itsu@10.12.194.1 itsu-io <command>`.
Results are recorded in the **ITSU IO Bring-up** checklist artifact (Yes / No / Skip + note per test).

## Results (2026-11-08)
| Status | Tests |
|---|---|
| ✅ pass | boot, usbc, display, touch¹, wifi, bt, power, rs485-loop, wiegand-loop, rsid-precheck, rsid-enum⁴, pwrbtn, buzzer, relay, leds, eth³ |
| ⏳ pending | door1, door2², rsid-app⁵ |
| ❌ fail | thermal (85.6 °C + throttling with the kiosk UI, finding 8) |
| not run yet | relay-contacts, rs485-term, rs485-ext, wiegand-ext, eth-leds, poe, pwr-12v, pwr-usbc, pwr-switch, rail-wgnd, rail-rfid, backlight-i, rfid-comms (blocked, findings 3–4) |

¹ Re-checked after the 90° orientation change (no DT rotation, raw touch coordinates).
² Round 1 logged no change on IN1/IN2 during its 40 s window; being redone in round 2.
The door inputs reading "open" at rest also proves 5V_PER is live (it biases Q2A/Q2B),
so the camera rail fault is at U4 or after it.
³ Direct link to a Mac Studio port: 1 Gb/s full duplex, 872 Mb/s out / 856 Mb/s in over SSH, 0 errors,
no link drops once EEE is off (finding 12). DHCP/internet against a real router is still to do; the
cable used was connected to the Mac, which runs no DHCP server.
⁴ 2026-11-12, after the bench fix (finding 11):
- The F450 enumerates at high speed (2aad:6373) as `/dev/ttyACM0` plus UVC.
- Over `rsid_py` 1.3.1: ping OK, firmware OPFW 9.16.1.1, serial 20126231014399A27FM10464-100, 1 user enrolled.
- Preview runs at 704×1280 portrait MJPEG, ~14 fps.
- Non-root use needs the app's `deploy/99-realsense-id.rules`; without it the preview fails with `uvc_open: Access denied`.
⁵ 2026-11-12: the app runs from boot with the camera.
- The live feed shows on the panel during Init Mode and on demand with `itsu-camview`.
- Face auth can't be tested yet: the unit isn't bound to the dashboard server, so the app denies all
  sessions. The kiosk README has details.

## Guided rounds
`rounds/` holds hands-on test sequences shown full-screen on the round panel. Start one with
`setsid -f foot -o font=monospace:pixelsize=30 -o pad=120x110 /tmp/roundN.sh` (with
`XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0`). A press of SW1 starts the round;
power-key handling is inhibited while it runs. Results go to `/tmp/roundN.log`.
- `round1.sh`: power button, buzzer, relay, LEDs, touch-edge taps, door inputs, buzzer sweep.
- `round2.sh` + `touchpaint.py`: door inputs (90 s), then a draw-with-your-finger touch check.

## PoE test
Power path (schematic): MP8008 PD → flyback → `POE_12V_VOUT` (12 V / 2.1 A) → D19 → R68 0R → `INT_12V`.
The 12V jack goes through U6 LM74202 ideal diode → R66 0R → `INT_12V`, so the two are diode-ORed.
USB-C VBUS feeds the TPS2117 5V mux, so **while USB-C is plugged a PoE failure is masked**.
D6 won't light: R28 isn't fitted, and it would only signal T2P on PoE+.

The 0.5 s power logger (`itsu-powerlog`) was removed from the repo and the bring-up unit. For a new
power test, sample `vcgencmd get_throttled`, `vcgencmd pmic_read_adc EXT5V_V` and the eth0 carrier by hand.
The journal is persistent: after each step, read `journalctl --list-boots`; a new boot ID means the unit reset.
1. Running on 12V + USB-C: plug the PoE cable. Expect no reset, `thr=0x0`, eth=1.
2. Unplug the 12V. Expect no reset. The backlight stays on, since it now runs from PoE 12V.
3. Unplug USB-C as well (expect no reset), then unplug and replug the PoE cable to confirm a cold boot on
   PoE alone. Reach the unit over Ethernet or the Wi-Fi AP, since the USB-C gadget is gone.

## Pin map (from the V1 schematic)
| GPIO | Net | Function | Notes |
|---|---|---|---|
| 2 | RS485_RX_ENn | U9 THVD1400 /RE | R17 10k pull-up: receiver off by default |
| 3 | RS485_TX_EN | U9 DE | R20 10k pull-down: driver off by default |
| 4 | CAM_RST | Q8A → RealSense EXT_RSTn | **HIGH = reset held**; GPIO4 default pull-up holds the module in reset at boot |
| 5 | IN2_DOOR_STAUS | J9-2 door input via Q2B | HIGH = contact closed to GND |
| 6 | IN1_DOOR_OUT | J9-1 door input via Q2A | HIGH = contact closed to GND |
| 7 | 30V_EN | backlight boost U7 | done (gpio-backlight) |
| 8 / 9 | U_TX / U_RX | UART3 → U14 TXU0202 → J12 (RFID) | see findings |
| 10 | 5V_USB_RS_450_EN | U4 → 5V_USB_RS_450 (J100) | |
| 11 | 5V_EXT_FLT | FAULT of U4/U11/U8/U13 (open drain) | LOW = fault; R77 300k pull-up, use internal pull-up |
| 14 / 15 | UART_TX / UART_RX | UART0 → U9 D / R | kernel console currently on ttyAMA0 |
| 16 / 17 | DSP_RESET / TP_RESET | inverted via Q6B / Q6A | done |
| 18 | BUZ_PWM1 | Q1A → LS1 buzzer (5V) | BUZ_PWM2 (GPIO19, R57) not fitted |
| 20 / 21 | W_D0 / W_D1 | Wiegand **receivers** Q7A/Q7B on J13-1/2 | HIGH = line pulled low; needs 5V_WGND on |
| 22 | 5V_WGND_EN | U8 → 5V_WGND (Wiegand bias) | |
| 23 | RELAY_ON | Q1B → K1 AGQ200S12Z coil (INT_12V) | needs 12V/PoE |
| 24 | RS485_TERM_RES_OFF | K2 CPC1114N (normally closed) | LOW = 120R termination ON |
| 25 / 26 | DSP_PWM / TP_INT | panel CABC out / touch IRQ | done |
| 27 | 5V_USB_RFID_EN | U11 → 5V_USB_RFID (J12-1) + U14 OE | |

## Test sequence
Order: things that need nothing first, then measurements, then external equipment.

| ID | Test | Who | Needs | Command / method | Pass when |
|---|---|---|---|---|---|
| boot | eMMC boot, SW2 forces USB boot | done | | | verified 2026-11-08 |
| usbc | USB-C device port (Ethernet gadget) | done | | | verified |
| display | DSI panel + backlight | done | 12V | | verified |
| touch | CST836U touch | done | | | verified (paint test) |
| wifi | Wi-Fi AP `ITSU-bringup` | Claude | | `itsu-io wifi` | itsu-ap active on wlan0 |
| bt | Bluetooth controller | Claude | | `itsu-io bt` | controller present |
| power | CM5 5V input, flags, temperature | Claude | 12V | `itsu-io power` | EXT5V ≥ 4.9 V, no under-voltage bit |
| thermal | Temperature under sustained load | Claude | 12V | `stress` 5 min + `itsu-io power` | < 80 °C, no throttling |
| leds | D2 activity / D1 power LEDs | you | | `itsu-io leds` | D2 blinks fast, then D1 blinks slow |
| pwrbtn | SW1 power button | you | | `itsu-io pwrbtn` | KEY_POWER printed, unit stays up |
| buzzer | LS1 buzzer | you | | `itsu-io buzzer`, `itsu-io buzzer-sweep` | audible beep; note loudest frequency |
| relay | K1 relay clicks | you | 12V | `itsu-io relay click` | 3 clicks |
| relay-contacts | K1 contacts on J15 | you | 12V, meter | `itsu-io relay on/off` | COM–NO closed when on, COM–NC when off |
| door1 | Door input IN1 (J9-1) | you | wire | `itsu-io doors` + short J9-1 to J9-3 | IN1 CLOSED shown |
| door2 | Door input IN2 (J9-2) | you | wire | `itsu-io doors` + short J9-2 to J9-3 | IN2 CLOSED shown |
| rs485-loop | U9 driver → receiver echo | Claude | | `itsu-io rs485-loop` | 3/3 frames echoed |
| wiegand-loop | Wiegand receivers via U9 driver | Claude | | `itsu-io wiegand-loop` | idle 00, A low 10, B low 01 |
| rs485-term | 120R termination switch K2 | you | meter | `itsu-io term on/off`, measure J13-1↔J13-2 | ≈120 Ω on, ≫1 kΩ off |
| rs485-ext | RS485 to an external device | you | USB-RS485 adapter | ttyAMA0 115200 | data both ways |
| wiegand-ext | External Wiegand reader | you | reader + card | capture on GPIO20/21 | card bits received |
| eth | Ethernet link + DHCP | you + Claude | cable | `itsu-io eth` | link up, IP, gateway ping |
| eth-leds | J3 link/activity LEDs | you | cable | observe | green/yellow light & blink |
| poe | Boot from PoE | you + Claude | PoE switch/injector | see "PoE test" below | no reset on hand-over, cold boot on PoE alone |
| pwr-12v | 12V input + rails | you | meter | measure INT_12V, 5V_MAIN | 12 V ±5 %, 5.0–5.1 V |
| pwr-usbc | Boot on USB-C alone | you | | unplug 12V/PoE | boots (no backlight expected) |
| pwr-switch | 12V ↔ USB-C hand-over | you | | plug/unplug 12V while running | no reboot |
| rail-wgnd | 5V_WGND switch | you | meter | `itsu-io rail wgnd on/off` | 5 V on, 0 V off, fault ok |
| rail-rfid | 5V_USB_RFID + V_BUF on J12 | you | meter | `itsu-io rail rfid on`, measure J12-1 and J12-5 | J12-1 = 5 V; record J12-5 |
| rsid-precheck | ⚠ J100 5V-to-shield check | you | meter | unpowered: ohms J100 S1/S2 ↔ GND with F450 fitted | not a short |
| rsid-enum | RealSense ID F450 enumerates | Claude | after precheck | `itsu-io rsid on` | lsusb shows the F450, /dev/ttyACM0 |
| rsid-app | Face auth in the kiosk app | you + Claude | F450 | kiosk app | preview + auth works |
| rfid-comms | RFID reader on J12 | blocked | reader | — | after the J12 findings are resolved |
| backlight-i | Backlight LED current | you | meter | measure across R114 / R67 | ≈0.5 V (20 mA per string) |

## Findings to resolve (from the schematic review)
1. ~~RealSense 5V goes only to J100 shield tabs S1/S2.~~ **Resolved:** the F450 documentation puts Vin on pins 51/52 (the side tabs) and GND on 53/54; RealSense's USB interposer reference wires them the same way.
2. **RealSense is held in reset at boot**: GPIO4 has a default pull-up and Q8A inverts it. Software (overlay `gpio-hog` or the app) must drive GPIO4 low.
3. **RFID J12: V_BUF has no source** — R147 (GPIO_VREF_BUF) and R149 (5V_USB_RFID) are both NI, so U14's B side and J12-5 are unpowered. USB option R148/R150 is also NI.
4. **RFID U14 channels look crossed**: as drawn GPIO8 (TX) enters B2→A2Y back into GPIO9, and J12 RX2 enters A1→B1Y back out to TX2. Verify against the TXU0202 pin functions.
5. **Wiegand is receive-only** (Q7A/Q7B + diodes); the CM5 cannot transmit Wiegand on J13. Confirm that matches the product need (the app has a Wiegand *transmitter* to an access panel).
6. **UART0 = RS485 and the kernel console.** Bring-up enabled `console=ttyAMA0`; remove it for production so boot messages never reach the RS485 driver.
7. **EEPROM_nWP tied low (R133 0R)** → CM5 bootloader is write-protected on ITSU. Fine for production; bootloader updates need R133 removed or the CM5 IO board.
8. **Thermal**: the CM5 has no heatsink (J14 fan not fitted). Measured 2026-11-08 in open air:
   - Bare module ≈ **20 K/W**: idle 2.2–2.9 W → 70–84 °C, soft-throttling at 80 °C+. A compile reached 74.7 °C.
     The kiosk UI demo (QtWebEngine in software rendering, ~2 cores) reached 85.6 °C and throttled to 1.5 GHz.
   - No hidden heater: temperature tracks the CM5's own rail power. Turning the backlight off changed
     nothing measurable.
   - Software fixes applied:
     - CPU governor **schedutil**. Raspberry Pi OS's ondemand tuning held the idle CPU at 2.4 GHz / 0.85 V
       ~85% of the time; now ~0% at 0.75 V, ≈0.5 W and ~7 °C less.
     - The standby screen that paused CSS animations (~3% CPU instead of ~150%) was removed.
   - Still needed: a heatsink (or thermal path to the enclosure). Any real load (animated UI, the app) will
     throttle without one.
9. **RTC backup**: VBAT (J1-76) has no battery on the board; time is lost at power-off without network time.
10. From display bring-up: fixed-30V backlight vs 40 mA spec, J8 pin 1 TP_IOVCC vs panel TP_GND, panel VCI/IOVCC at 3.3 V abs max, CM5 5V ≈ 4.92 V.
11. **RealSense 5V rail dead**: C60 (U4 TPS25221 output, 5V_USB_RS_450) reads 0 V with GPIO10/EN high, so the F450 never powers up or enumerates. Hardware fix pending.
    - **Resolved 2026-11-12.** After further bench work the F450 enumerates and streams (results table, note 4).
      The history below is kept for reference.
    - 2026-11-09, after the 5V fix: still no USB device. U4 reports no fault (GPIO11 high), and every xHCI port reads
      `Not-connected` (debugfs portsc) through power and reset cycles. No kernel USB event at all, so the F450's
      D+ pull-up never appears. A P/N swap would still show an attach followed by enumeration errors.
    - Data path checked against the netlists (IPC-356) and datasheets, all correct:
      CM5 J4-134 USB3-0-DP / J4-136 USB3-0-DM (CM5 datasheet) → J100-46/48 → flat cable ATT272106 straight
      through (J2-n ↔ J1-n, 5V on S1/S2, GND on S3/S4) → F450 pin 46 USB_DP / 48 USB_DM.
      The F450 needs nothing else for USB (RealSense USB interposer reference design).
    - J100's pad pattern seen from its mating face (it's on the bottom side) matches the F450 plug's pin-1 drawing:
      odd row and 5V fittings at the pin-1 end. U4's limit with R80 = 47k is ≈1.15 A, against the F450's 0.72 A peak.
    - Next, on the bench: J100-15 (EXT_RSTn) with GPIO4 low should read ≈3 V, pulled up by the F450's own VCC_IO.
      ≈0 V means the F450 is unpowered or Q8A is holding it in reset. Also check both cable ends are seated with
      pin 1 matching. A cable rotated 180° would put 5V onto the F450's GND fittings.
12. **Ethernet EEE link flapping**: with Energy-Efficient Ethernet on, the gigabit link went down every 2–5 s
    (148 carrier changes in a few minutes; 9 in 25 s), so DHCP never completed. `ethtool --set-eee eth0 eee off`
    stopped it at once. Fixed persistently with `dtparam=eee=off` in config.txt (also in `prepare-image.sh`).
13. **USB-C gadget handed the host a default route + DNS** (NM `shared` mode). A Mac that lost its own
    Ethernet then sent its internet through the unit and went offline. Fixed with a dnsmasq-shared.d drop-in
    that sends no router/DNS option on usb0 (in `firstboot/user-data`; applied on the bring-up unit).
14. **Phantom touch (CST836U)**: the controller reported a finger held at ~(130, 273) for 15+ min with nothing on
    the glass. X drifted slowly and Y was fixed, ~5–18 events/s, keeping the UI busy. The backlight had no effect.
    Resetting the controller (driver unbind/bind → TP_RESET) cleared it at once. Likely baseline drift as the
    panel warmed. Mitigation to add: a watchdog that resets the controller when a touch is held unnaturally long.
    Ask the panel vendor about the CST836U baseline / auto-recalibration settings.
