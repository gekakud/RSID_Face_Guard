# RSID Face Guard — Terminal Bring-up (Raspberry Pi 5)

How to take a clean Raspberry Pi 5 to a working door terminal. It covers the
terminal only, no server is needed. The terminal API is in
[DEVICE_SERVER_API.md](DEVICE_SERVER_API.md). Day-to-day use and the
`rsid_py` fix are in [howto.md](howto.md).

Entry point: `main_web.py` (PySide6 + QtWebEngine, UI in `demo_ui/`).

## 1. Ways to run it

Two independent choices:

| Choice | Option A | Option B |
|---|---|---|
| **How it starts** | **Manual**: `./run_main_web.sh` in a terminal | **Service**: `face-guard.service`, starts on boot |
| **How it looks** | **Kiosk**: `KIOSK_BORDERLESS = True`, fullscreen, no border | **Window**: `KIOSK_BORDERLESS = False`, normal window |

Any combination works. Typical: window + manual while developing, kiosk +
service in production. `RUN_ON_REAL_SCREEN` must be `True` for either look to be
applied (the window is then placed on the small display).

## 2. Versions

Read from the reference Pi.

| Item | Version / value |
|---|---|
| Board | Raspberry Pi 5, aarch64 |
| OS | Raspberry Pi OS on Debian 13 "trixie" |
| Session | lightdm → labwc (Wayland), Xwayland on demand |
| System Python | 3.13.5 (not used) |
| Project Python | **3.11.9**, built from source into `/usr/local/bin/python3.11` |
| `rsid_py` | 1.3.1, prebuilt for CPython 3.11 aarch64 |
| numpy / requests / Pillow | 2.4.6 / 2.34.2 / 12.3.0 |
| PySide6 (full metapackage) | 6.11.2 |
| lgpio / evdev / pyzbar | 0.2.2.0 / 2.0.0 / 0.1.9 |
| NetworkManager | 1.52.1 |
| labwc / wlr-randr | 0.9.8 / 0.4.1 |

Python **must be 3.11**, because the prebuilt module is
`rsid_py.cpython-311-aarch64-linux-gnu.so`. On Bookworm, `python3.11` comes from
apt. On trixie it does not exist, so build it (step 3.2).

`cryptography` and `cv2` are **not needed**. Installation QRs are unsigned, and
`cv2` is only used in `qr_scanner/poc.py` and `other/`.

### Hardware

- Intel RealSense ID F45x (USB ID `2aad:6373`), serial port `/dev/ttyACM0`.
- Small 720x720 display (HDMI), touch optional.
- GWIOT USB HID card reader, needed in `card_only` and `card_and_face` modes.
- Door relay on GPIO 18, active low (`RELAY_PIN`, `RELAY_ACTIVE_LOW`).

## 3. Install

### 3.1 Clone

```bash
cd /home/geka
git clone https://github.com/gekakud/RSID_Face_Guard.git
cd RSID_Face_Guard
```

The service file and docs assume user `geka` and this path. For another user,
edit `face-guard.service` (`User`, `Group`, paths, `XDG_RUNTIME_DIR=/run/user/<uid>`)
and the user name in `deploy/50-faceguard-nm.rules`.

### 3.2 Python 3.11 (only if the OS has none)

```bash
python3.11 --version || echo "build it"
```

On trixie:

```bash
sudo apt update
sudo apt install -y build-essential pkg-config libbz2-dev libffi-dev \
  libgdbm-dev libgdbm-compat-dev liblzma-dev libncurses-dev \
  libreadline-dev libsqlite3-dev libssl-dev tk-dev uuid-dev \
  zlib1g-dev libzstd-dev wget
cd /tmp
wget -q https://www.python.org/ftp/python/3.11.9/Python-3.11.9.tgz
tar xf Python-3.11.9.tgz && cd Python-3.11.9
./configure --enable-shared --with-ensurepip=install \
  --enable-loadable-sqlite-extensions --prefix=/usr/local
make -j"$(nproc)"        # several minutes
sudo make altinstall     # does not replace the system python3
sudo ldconfig
```

A warning about the `nis` module is harmless. *Not re-run on a clean Pi.*

### 3.3 Virtual environment

```bash
cd /home/geka/RSID_Face_Guard
python3.11 -m venv .venv
.venv/bin/python --version        # Python 3.11.x
```

### 3.4 `rsid_py`

```bash
cp rpi_py_build_lib/rsid_py.cpython-311-aarch64-linux-gnu.so \
   .venv/lib/python3.11/site-packages/
sudo cp rpi_py_build_lib/librsid.so rpi_py_build_lib/librsid_c.so /usr/lib/
sudo ldconfig
.venv/bin/python -c "import rsid_py; print(rsid_py.__version__)"   # 1.3.1
```

Without the system copy, set `LD_LIBRARY_PATH=$PWD/rpi_py_build_lib`. Both
launchers already do this.

### 3.5 Python packages and system libraries

```bash
.venv/bin/pip install --upgrade pip
.venv/bin/pip install numpy requests Pillow PySide6 lgpio evdev pyzbar
sudo apt install -y libzbar0 x11-utils
```

- `PySide6` must be the **full** package. QtWebEngine is in `PySide6-Addons`, not
  in `PySide6-Essentials`.
- `libzbar0` is the native library for `pyzbar` (QR scan). It is present on the
  reference Pi. On trixie the apt name may be `libzbar0t64`. *Not checked.*
- `x11-utils` gives `xdpyinfo`, which the launchers use only in `xcb` mode.
- `requirements.txt` also lists optional items (`gpiozero`, LED and neopixel
  packages). Skip them unless you use `wiegand_gpio` or the `other/` scripts.
- Install packages as the run user, into the venv, without `sudo`.

Older PySide6 builds needed `libwebp.so.6` and `libtiff.so.5` symlinks. With
PySide6 6.11.2 on this Pi, QtWebEngine links `libwebp.so.7` directly and the
symlinks do not exist. If your import fails with those names, see
[howto.md](howto.md) section 7.

Check the whole stack:

```bash
LD_LIBRARY_PATH=$PWD/rpi_py_build_lib .venv/bin/python -c \
 "from PySide6.QtWebEngineWidgets import QWebEngineView; import rsid_py; print('OK', rsid_py.__version__)"
```

---

## 4. Permissions

### 4.1 Groups

```bash
sudo usermod -aG dialout,gpio,video,plugdev,input,render,netdev geka
```

Log out and in (or reboot) afterwards.

| Group | Needed for |
|---|---|
| `dialout` | the RealSense serial port `/dev/ttyACM0` |
| `gpio` | relay through `/dev/gpiochip*` (`lgpio`) |
| `video` | `/dev/video*` |
| `plugdev` | raw USB access to the camera, through the udev rule below |
| `input` | the GWIOT card reader, read from `/dev/input/event*` through `evdev` |
| `render` | GPU access for Chromium in GPU mode |
| `netdev` | NetworkManager, only when joining Wi-Fi from a QR |

The service sets `SupplementaryGroups=dialout gpio video plugdev input render`
itself, so it does not depend on the login groups.

### 4.2 udev rule for the camera (required when not running as root)

`rsid_py` opens the raw USB node (`/dev/bus/usb/BBB/DDD`), which is `root:root
0644` by default. A non-root run, and especially the service, then fails with
`uvc_open(...) failed with: Access denied`. Running under `sudo` hides this.

```bash
sudo cp deploy/99-realsense-id.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=2aad
lsusb | grep 2aad                     # note the bus and device numbers
ls -l /dev/bus/usb/<bus>/<device>     # expect root plugdev, mode 0660
```

The rule matches USB ID `2aad:6373` and sets `MODE=0660, GROUP=plugdev`.

### 4.3 polkit rule for Wi-Fi from a QR (only if `APPLY_NETWORK_PROFILE = True`)

Skip this for a cabled terminal, or when you set `APPLY_NETWORK_PROFILE = False`.
It is `True` in `config.py` now.

`provisioning/network.py` runs `nmcli`. A systemd service has no login session,
so polkit refuses it with `Insufficient privileges`. This rule allows it:

```bash
sudo cp deploy/50-faceguard-nm.rules /etc/polkit-1/rules.d/
sudo systemctl restart polkit
journalctl -u polkit -b | tail -5     # no "Error compiling script"
```

The rule names the user `geka`. Edit it for another user. Do not run the service
as root to avoid this, because that breaks the camera and display setup.

### 4.4 File ownership

Everything in the project must belong to the user that runs the app. Files left
owned by another user from earlier `sudo` runs break the service. `face_guard.log`
is opened at import time, so an unwritable log raises `PermissionError` and the
service crash-loops. Once the service is set up, do not run the app with `sudo`.

## 5. Configuration for a terminal without a server

Edit `config.py`:

| Setting | Terminal-only value | Why |
|---|---|---|
| `DB_MODE` | `"local"` | Uses `user_database_local_dev.json` and never contacts a server. The default is `"remote"`, which syncs users from the server once the device is paired. |
| `DEVICE_MODE` | your choice | Used because no server supplies a mode. `card_only`, `card_and_face`, `face_only` (default) or `time_registry`. |
| `CARD_READER_BACKEND` | `"gwiot_hid"` | Real USB HID reader. `"wiegand_gpio"` is the older GPIO reader, `"simulated"` is for development. Not used in `face_only`. |
| `RUN_WITH_RELAY` | `True` | Drives the relay. Set `False` on a bench without relay hardware. |
| `INIT_MODE_ENABLED` | `False` | Init mode scans a QR for `INIT_MODE_DURATION_SEC` (8 s) at every start. With no server it only delays start-up. Per the comment in `config.py`, `False` gives a zero-length window. *Not tested.* |
| `APPLY_NETWORK_PROFILE` | `False` | No Wi-Fi from a QR, so no polkit rule is needed. |
| `KIOSK_BORDERLESS` | see section 7 | Fullscreen or window. |

Users in local mode live in `user_database_local_dev.json` (card ID → name,
`active`, `faceprints`). The format is in
[DEVICE_SERVER_API.md](DEVICE_SERVER_API.md) section 7. A terminal that was never
paired has no `device_identity.json` and runs on these local settings.

## 6. Run it

The launchers default to native Wayland with GPU rendering:

```
RSID_GPU=1  QT_QPA_PLATFORM=wayland  WAYLAND_DISPLAY=wayland-0  XDG_RUNTIME_DIR=/run/user/1000
```

You can override any of them in the environment.

### 6.1 Manually

Run from the desktop session of the run user, or from SSH. The script sets the
variables above and `LD_LIBRARY_PATH`.

```bash
cd /home/geka/RSID_Face_Guard
./run_main_web.sh
```

It logs to the terminal and to `face_guard.log`, and does not wait for Enter at
the end. Stop it with `Ctrl+C`, `Ctrl+Q` or `Esc` on a keyboard, or
`pkill -f main_web.py` over SSH.

Software rendering, if GPU mode has a problem:

```bash
RSID_GPU=0 QT_QPA_PLATFORM=xcb ./run_main_web.sh
```

Without the script:

```bash
LD_LIBRARY_PATH=$PWD/rpi_py_build_lib RSID_GPU=1 QT_QPA_PLATFORM=wayland \
  WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 .venv/bin/python main_web.py
```

`main_web.py` also accepts `-p <port>` (device port) and `-c <n>` (camera
number, `-1` = autodetect).

### 6.2 As a service (starts on boot)

Do sections 4.2 and 4.4 first.

1. **Desktop auto-login for the run user.** The service needs the labwc session,
   so the Wayland socket must exist. Use `sudo raspi-config` → System Options →
   Boot / Auto Login → Desktop Autologin. *Not checked on the reference Pi.*
2. **Install and start:**

   ```bash
   sudo cp face-guard.service /etc/systemd/system/face-guard.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now face-guard.service
   systemctl status face-guard.service
   journalctl -u face-guard -f
   ```

The unit runs `run_service.sh`, not `run_main_web.sh`. It waits up to 60 s for
the Wayland socket (`/run/user/1000/wayland-0`), or for X when using `xcb`, then
starts Python with `exec` so `SIGTERM` reaches the app. If the display never
appears it exits non-zero and `Restart=always` retries.

| Setting in `face-guard.service` | Why |
|---|---|
| `User=geka`, `Group=geka` | the app does not run as root |
| `QT_QPA_PLATFORM=wayland`, `WAYLAND_DISPLAY`, `RSID_GPU=1` | GPU mode on Wayland |
| `XDG_RUNTIME_DIR=/run/user/1000`, `DISPLAY=:0`, `XAUTHORITY` | display access |
| `LD_LIBRARY_PATH=.../rpi_py_build_lib` | finds `librsid*.so` |
| `SupplementaryGroups=dialout gpio video plugdev input render` | device access |
| `StartLimitIntervalSec=0`, `Restart=always`, `RestartSec=5` | early-boot retries never disable the unit |
| `TimeoutStopSec=15` | the app shuts down in about 6 s |
| `After=graphical.target` | no network wait, the app works offline |

On the reference Pi the unit is **not installed** (`systemctl is-enabled` said
`not-found`), so the service in the Wayland/GPU setup has not been seen running.

```bash
sudo systemctl restart face-guard
sudo systemctl stop face-guard
sudo systemctl disable --now face-guard     # turn auto-start off
journalctl -b -u face-guard | grep -E 'Display .* is up|not available'
```

## 7. Kiosk or window

Both are set in `config.py`, so the service and the manual run behave the same.

| Setting | Kiosk | Window |
|---|---|---|
| `RUN_ON_REAL_SCREEN` | `True` | `True` |
| `KIOSK_BORDERLESS` | `True` (fullscreen, no border) | `False` (normal window, `WINDOW_WIDTH` x `WINDOW_HEIGHT` = 720x720) |

In kiosk mode the window fills the whole output. The UI is drawn for 720x720, so
the output mode must match the panel. If the screensaver circle looks like an
ellipse, the Pi is driving a 4:3 mode (for example 1024x768) into a square
panel. Check, and try a square mode:

```bash
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 wlr-randr
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 wlr-randr --output HDMI-A-2 --custom-mode 720x720@60
```

The `720x720@60` mode is *untested on the panel*. If the screen goes blank, set the
old mode back over SSH. To keep it, add `video=HDMI-A-2:720x720@60` to
`/boot/firmware/cmdline.txt`, or run the command from the labwc autostart file.
Use your own output name (`HDMI-A-2` on the reference Pi).

With one screen, Wayland needs no window placement. With two screens, native
Wayland ignores the app's window position, so use `xcb` or set it in labwc.

**Keep a way out** when you first try kiosk: a USB keyboard (`Ctrl+C`, `Ctrl+Q`,
`Esc`), or SSH (`sudo systemctl stop face-guard`, or `pkill -f main_web.py` for a
manual run).

---

## 8. Check that it works

A good start logs lines like these (names vary with the device):

```
[INFO] Auto-detected device on port: /dev/ttyACM0
[info] [DiscoverDevices] Detected device type F45x
[INFO] Device configured successfully
[INFO] Relay initialized
[INFO] FaceAuthenticator connected
[info] [Preview] Preview started!
Web UI loaded ok=True
```

The window opens on `demo_ui/`, scans for a QR during init mode, then rests on
the screensaver with the camera off. A registered card tap (card modes) or a
screen tap (`face_only`) starts a session and streams the preview.
`NoFaceDetected` warnings with nobody in front of the camera are normal.

## 9. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `Failed importing rsid_py` | Module or native libraries not found. Step 3.4, or [howto.md](howto.md) section 6. |
| `Unknown device type` and a traceback at start | No RealSense camera is connected, or the serial port is not readable. Check `lsusb \| grep 2aad`, `ls /dev/ttyACM0`, and the `dialout` group. |
| `uvc_open(...) failed with: Access denied` | Not root and no udev rule. Step 4.2. |
| `PermissionError` on `face_guard.log`, service restarts in a loop | Project files owned by another user. Section 4.4. |
| Window is blank or the page never loads | Try software mode: `RSID_GPU=0 QT_QPA_PLATFORM=xcb ./run_main_web.sh`. |
| `ImportError: libwebp.so.6` or `libtiff.so.5` | Older PySide6. [howto.md](howto.md) section 7. |
| `cannot connect to X server` or no Wayland socket | The desktop session is not running. Set up auto-login (step 6.2). |
| Circle looks like an ellipse | Wrong output mode. Section 7. |
| Card does nothing | Wrong `CARD_READER_BACKEND`, or the user is not in the `input` group. |
| `Insufficient privileges` when joining Wi-Fi | polkit rule missing. Step 4.3. |

## 10. Rebuilding `rsid_py` (only if you change the SDK)

The repo already holds a prebuilt module in `rpi_py_build_lib/`. Rebuild only to
update RealSenseID. `RealSense_official/` in this repo is a partial copy: it has
`src/` and `wrappers/` but **no top-level `CMakeLists.txt`**, so run the build
from a full RealSenseID SDK checkout. The flow, from the old Linux notes:

```bash
sudo apt install cmake gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib
# in the root of the full SDK checkout
mkdir build && cd build
cmake .. -DRSID_PY=ON -DRSID_PREVIEW=ON -DCMAKE_BUILD_TYPE=Release
cmake --build . --config Release
```

Then copy the new `rsid_py*.so`, `librsid.so` and `librsid_c.so` into
`rpi_py_build_lib/` and repeat step 3.4. *I did not run this build.*

## 11. Minimal command sequence (trixie, run as `geka`)

```bash
# 1. Python 3.11 (see 3.2), then:
cd /home/geka/RSID_Face_Guard
python3.11 -m venv .venv
cp rpi_py_build_lib/rsid_py.cpython-311-aarch64-linux-gnu.so .venv/lib/python3.11/site-packages/
sudo cp rpi_py_build_lib/librsid.so rpi_py_build_lib/librsid_c.so /usr/lib/ && sudo ldconfig

# 2. Packages
sudo apt install -y libzbar0 x11-utils
.venv/bin/pip install numpy requests Pillow PySide6 lgpio evdev pyzbar

# 3. Permissions (then log out and in)
sudo usermod -aG dialout,gpio,video,plugdev,input,render,netdev geka
sudo cp deploy/99-realsense-id.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=2aad

# 4. Configure config.py (section 5), then run
./run_main_web.sh

# 5. Or as a service
sudo cp face-guard.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now face-guard
```
