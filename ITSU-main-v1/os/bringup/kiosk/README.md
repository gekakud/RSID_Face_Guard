# ITSU kiosk (bring-up state, 2026-11-12)

The face-guard UI (`gekakud/RSID_Face_Guard`, branch `new_qr_code_test`) is a
720x720 QtWebEngine window. On ITSU it runs under **labwc** (Wayland) on the round DSI panel,
with GPU rendering on native Wayland (`RSID_GPU=1`, `QT_QPA_PLATFORM=wayland`, needs `libwayland-egl1`).
`touch ~/.config/itsu-kiosk/software` switches it to Xwayland and software rendering (`xcb`).
The app is deployed with [`../../rsid-port/`](../../rsid-port/README.md).

## Boot chain
1. `raspi-config nonint do_boot_behaviour B2`: console autologin as `itsu` on tty1.
2. `~/.bash_profile` ([bash_profile](bash_profile)): on tty1 only, `exec labwc`.
3. `~/.config/labwc/autostart` ([labwc/autostart](labwc/autostart)):
   - sets the DSI output transform to `normal`;
   - starts the kiosk supervisor [`itsu-kiosk`](itsu-kiosk), installed in `~/itsu-kiosk/`.
4. `~/.config/labwc/rc.xml` ([labwc/rc.xml](labwc/rc.xml)):
   - every window opens fullscreen with no decorations, so there's no title bar and the UI fills the circle;
   - touch (CST836U) is mapped with mouse emulation for X11 apps.

The UI is on screen about 20 s after power-on.

## Always a UI on screen
`itsu-kiosk` keeps exactly one UI running and restarts whatever exits:
- **Face-guard app** (`main_web.py`): runs only when `~/.config/itsu-kiosk/app-enabled`
  exists **and** a RealSense serial port (`/dev/ttyACM*`) is present.
- **Otherwise, the standby screen** ([`kiosk_standby.py`](kiosk_standby.py)): the web UI's
  screensaver (logo, clock, "tap to enter").
  - Its CSS animations are paused. That cuts the software rendering from ~150% CPU to ~3%,
    and the CPU stays in the mid 70s °C instead of throttling at 85.
  - A tap shows the page's idle screen; standby returns to the screensaver after ~30 s.
  - If the page fails to load or its renderer dies, it reloads.
  - It hands over to the app when the camera appears.
- **If the app dies within 60 s,** the standby screen is held 2 min before the next try,
  so a crashing app can't leave the panel black.
- **If labwc itself dies,** the tty1 login ends, getty logs in again and the whole chain restarts.
  - Tested 2026-11-08: the UI was back ~2 s after `kill -9` of the UI and ~1 s after `kill -9` of labwc.
- **Nothing blanks the screen:**
  - labwc has no idle blanking (no swayidle);
  - Xwayland's screensaver timeout is 0 and it has no DPMS;
  - the backlight is a plain on/off GPIO.

- **Bring-up camera view:** a pending request from [`itsu-camview`](itsu-camview) takes priority. See below.

Log: `/tmp/itsu-kiosk.log`. The app is enabled on the bring-up unit (2026-11-12). To enable it
elsewhere, deploy it with `rsid-port/deploy-to-itsu.sh`, which also sets `app-enabled` and restarts the session.

## Face-guard app on ITSU
- **Camera:**
  - On from boot: `config.txt` sets `gpio=10=op,dh` (5V on) and `gpio=4=op,dl` (out of reset),
    also in `prepare-image.sh`.
  - Non-root access to its raw USB node needs the udev rule in `firstboot/user-data`.
- **Config:** `rsid-port/itsu.profile` sets the ITSU values in `config.py` (relay GPIO23 active high,
  `APPLY_NETWORK_PROFILE=False`, card reader `gwiot_uart`, device mode). `rsid-port/apply-profile.py` applies it.
- **[`configure-face-guard.sh`](configure-face-guard.sh) and [`face-guard-itsu.patch`](face-guard-itsu.patch)**
  are the original bring-up way of adapting a checkout; the deploy no longer calls them.
  The patch fixes three bugs, explained in its header and worth sending upstream:
  - an endless MutationObserver loop (renderer pegged at 100% and 1.5 GB);
  - tap-to-wake never reaching Python (`qwebchannel.js` blocked from the http:// page);
  - the idle MJPEG placeholder repainting the page 20 times a second.
  The app source now carries the first two (`gui_web/web_window.py`); they are untested on the current code.
  The third no longer applies, since `frame_server.py` was rewritten.
- **An unprovisioned device denies everything.** Sessions start only once the device is bound to the
  dashboard server: `is_page_ready` needs `binding.identity`.
  - Binding needs internet and a technician QR shown to the camera during the 8 s "Init Mode" window
    at each app start.
  - Until then, taps are ignored and nobody is authenticated. The relay stays off.
- **Where the live feed shows:**
  - in the app: the 8 s Init Mode window at every app start, and auth sessions once bound;
  - on demand: `itsu-camview [secs]` (default 120) asks the supervisor for a full-screen live view
    ([`camview.py`](camview.py), plain Qt, 14 fps, ~40% of one core). It frees the camera by
    stopping the app, ends on a tap or the timeout, then the kiosk returns to the app.
- **Seeing the page from ssh:** `itsu-kiosk` enables DevTools on `127.0.0.1:9222` (bring-up only).
  [`cdp.py`](cdp.py) uses it with no extra packages:
  - `cdp.py eval 'document.body.dataset.state'`;
  - `cdp.py shot /tmp/ui.png`;
  - `cdp.py anims`.
  
  App states: `screensaver-basic` is idle, `idle` is the camera view.

## Clock
The screensaver shows the time, so the unit needs correct time:
- **Time zone:** `Asia/Jerusalem`, set in `firstboot/user-data`.
- **No internet, no time sync:** without internet nothing syncs the clock. On the
  bring-up unit it was set from the Mac and written to the CM5 RTC.
- **Power-off loses the time:** the RTC keeps time across reboots, but with no VBAT
  battery (IO plan, finding 9) it is lost at power-off.

## Orientation
The panel's native top is the product's top. There is no DT `rotation`, the
labwc transform is `normal`, and touch reports raw coordinates with no swap or
invert. See `../display/README.md`.

## Software on the unit
```sh
# compositor + Qt/WebEngine runtime deps
sudo apt-get install -y --no-install-recommends labwc xwayland wlr-randr kanshi foot x11-utils git \
  fonts-dejavu-core fontconfig libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 \
  libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
  libxcb-xinput0 libnss3 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libasound2t64 libgbm1 \
  libegl1 libgl1 libopengl0 libxshmfence1 libxkbfile1 libwebp7 libtiff6 libzbar0 libdbus-1-3 libfontconfig1
sudo apt-get install -y liblgpio-dev swig libzbar0 libminizip1t64 libopus0 libsnappy1v5 \
  libwebpdemux2 libwebpmux3 libxfixes3 libpulse0
# the app's prebuilt libs expect the older sonames
sudo ln -s /usr/lib/aarch64-linux-gnu/libwebp.so.7 /usr/lib/aarch64-linux-gnu/libwebp.so.6
sudo ln -s /usr/lib/aarch64-linux-gnu/libtiff.so.6 /usr/lib/aarch64-linux-gnu/libtiff.so.5
```
- **Python 3.11.9 from source.** Trixie ships 3.13, but the prebuilt `rsid_py` is
  built for cp311. Build flags: `--enable-shared --with-ensurepip=install
  --enable-loadable-sqlite-extensions --prefix=/usr/local`, then `make altinstall`.
  Build deps: `build-essential pkg-config libbz2-dev libffi-dev libgdbm-dev
  libgdbm-compat-dev liblzma-dev libncurses-dev libreadline-dev libsqlite3-dev
  libssl-dev lzma tk-dev uuid-dev zlib1g-dev libzstd-dev`.
- **App:** clone to `~/RSID_Face_Guard`, then
  `/usr/local/bin/python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
  This installs PySide6 / WebEngine 6.12.0, numpy, pyzbar and lgpio.
- **RealSense ID:** copy from `rpi_py_build_lib/`:
  - `librsid.so` and `librsid_c.so` → `/usr/lib`;
  - `rsid_py.cpython-311-aarch64-linux-gnu.so` → `.venv/lib/python3.11/site-packages/`.
- **Camera USB permission:** `sudo cp deploy/99-realsense-id.rules /etc/udev/rules.d/`, then reload udev.
  Without it, the preview fails as non-root with `uvc_open: Access denied`, though the serial control link works.
  Installed on the bring-up unit 2026-11-12.

## Run the UI smoke test
```sh
cd ~/RSID_Face_Guard
setsid -f env DISPLAY=:0 QT_QPA_PLATFORM=xcb XDG_RUNTIME_DIR=/run/user/1000 \
  .venv/bin/python test_webengine_ui.py > /tmp/webengine-test.log 2>&1 < /dev/null
pkill -f "[t]est_webengine_ui"     # stop (the [t] keeps pkill from matching its own ssh command)
```
It opens on top of the kiosk window and cycles screensaver → camera → success → failed. "Camera could not start" is
expected: the browser can't open the RealSense.

## Known issues
- **Heat.** With no heatsink the CM5 reached **85.6 °C and throttled to 1.5 GHz in about 6 min** with the
  software-rendered app (IO plan, finding 8). 2026-12-13, with the current app and GPU rendering on native Wayland
  (this section's old "software only" cause no longer applies): 85-88 °C at idle, throttled (1.0-1.5 GHz,
  max 2.4 GHz), so the app is not the main cause. Cooling is unchecked.
  - On Xwayland the app's screensaver stands still because `itsu-kiosk` passed `--force-prefers-reduced-motion`.
    The GPU path drops that flag, so the animation runs.
  - **Memory:** after 32 h the renderer held 1.2 GB on the 2 GB board and swap was full. Cause not found.
- **App Wiegand transmitter defaults to GPIO22/23.** On ITSU those are 5V_WGND_EN and the relay.
  - It fails at start with "GPIO busy", only because the relay claims GPIO23 first.
  - There's no config switch to turn it off. ITSU has no Wiegand TX anyway (IO plan, finding 5).
  - The app needs a setting to disable it, or pins for ITSU.
- **Harmless console noise:** "Camera could not start" comes from the page's own getUserMedia; the app
  uses its MJPEG stream instead. "xrandr parse failed": labwc does the fullscreen.
- **RealSense F450:** works since the 2026-11-12 bench fix: enumeration, control link and preview.
  `camera_rotation` is 0°; set it once the module is mounted.

## Next steps
- Bind the unit to the dashboard server (internet + technician QR) to test face auth and the relay end to end.
- Give the app a switch for its Wiegand transmitter, and send `face-guard-itsu.patch` upstream.
- The repo's `face-guard.service` isn't needed on ITSU, since `itsu-kiosk` supervises the app.
- For production:
  - remove `console=serial0` from `cmdline.txt` (UART0 drives the RS485 transceiver);
  - drop DevTools (`QTWEBENGINE_REMOTE_DEBUGGING`) from `itsu-kiosk`.
