# rsid-port: RSID Face Guard on ITSU

Our scripts for putting the app on the ITSU V1 board. Kept apart from the original `bringup/` files.
Testing phase: a deploy wipes the app and its data, no rollback.

## Files
| File | What |
|---|---|
| [build-package.sh](build-package.sh) | Pack the runtime files of the working tree (committed or not) into a `.tar.zst` |
| [deploy-to-itsu.sh](deploy-to-itsu.sh) | Stop the app, remove it, copy the package, start it |
| [restart-app.sh](restart-app.sh) | Restart the app on the board, nothing else (no files touched) |
| [itsu.profile](itsu.profile) | `config.py` values for ITSU (device mode, card reader, relay, network) |
| [apply-profile.py](apply-profile.py) | Writes the profile into `config.py` (run by the deploy) |
| [backup-emmc.sh](backup-emmc.sh), [restore-emmc.sh](restore-emmc.sh) | Image the board's eMMC to a file and write it back |

## Deploy
```bash
ITSU-main-v1/os/rsid-port/build-package.sh /tmp/pkg          # prints the package path
ITSU-main-v1/os/rsid-port/deploy-to-itsu.sh /tmp/pkg/<package>.tar.zst [user@host]
```
Host defaults to `itsu@10.0.0.9` (Ethernet, from DHCP, so it can change). Takes about 1 minute.

The deploy:
1. Stops the app (removes `~/.config/itsu-kiosk/app-enabled`, kills `main_web.py`).
2. Deletes `~/RSID_Face_Guard`, **including `device_identity.json` and the user database**. Only `.venv` (the Python environment) is kept.
3. Unpacks the package and writes `itsu.profile` into `config.py`.
4. Installs the kiosk script `bringup/kiosk/itsu-kiosk`, disables the bring-up service `itsu-rfid-beep` (it holds the card reader port `/dev/ttyAMA3`, and the app crashes at start in the card modes while it runs; the buzzer no longer beeps on a card), and installs `libwayland-egl1` if missing.
5. Restarts the kiosk session. The app starts by itself and the script prints its log lines.

The board is **unpaired after every deploy**. Show the installation QR to the camera within the first 8 seconds after the app starts (`INIT_MODE_DURATION_SEC`). The server must be reachable and the board's clock correct (NTP on; the board has no clock battery).

The script uses `BatchMode`, so it needs your SSH key on the board (`ssh-copy-id itsu@10.0.0.9`). The board's login is `itsu` / `itsu`. Other SSH options: `SSH_OPTS="..."`.

## Settings
Edit [itsu.profile](itsu.profile): one `KEY=VALUE` per line, value is a Python literal, key must exist in `config.py`.
- `DEVICE_MODE` is only the fallback. After pairing, the server's mode overrides it (read once at boot).
- The deploy stops with an error on an unknown key or a bad value.
- Rendering is not in `config.py`. `itsu-kiosk` sets `RSID_GPU=1` and `QT_QPA_PLATFORM=wayland` (GPU on native Wayland, as `run_service.sh` does). To use Xwayland and software rendering: `touch ~/.config/itsu-kiosk/software` on the board and restart the session.

## What the package holds
Runtime folders only: `main_web.py`, `config.py`, `requirements.txt`, the two run scripts, and `card_backends_impl db demo_ui face_auth gui_web hardware observability provisioning provisioning_keys qr_scanner rpi_py_build_lib session`. It leaves out docs, server, Windows libs, SDK sources, logs and every `.json` file, and adds a `VERSION` file (commit, `-dirty` if there are uncommitted changes, build time).

## Back up the board
1. Shut the board down. Hold SW2 and power it on, with USB-C connected to this Pi.
2. `sudo rpiboot -d /usr/share/rpiboot/mass-storage-gadget64`
3. Find the disk: `lsblk -d -o NAME,SIZE,TRAN,MODEL`. Look for "Raspberry Pi multi-function USB device", 14.6G.
4. `./backup-emmc.sh /dev/sdX <folder with 16 GB free>`
5. Power-cycle the board without SW2.

Restore: same steps 1-3, then `./restore-emmc.sh /dev/sdX <image.img>`. It asks you to type `yes`. Both scripts refuse any disk that is not the CM5 USB gadget.

Backup taken 2026-12-10, before any OS change: `itsu-emmc-20261210-1326.img` (15,634,268,160 bytes) on a Kingston USB stick (ext4, label `itsu-backup`), not in git. sha256 `83d1d189862e5fa66f63ddb3172d5176f8f137177fc57c86ae977b864173479e` (disk and image matched). It is the only copy.

## Status
- Run on the board: the first version of the build and deploy, QR pairing over Ethernet, GPU mode on native Wayland (after installing `libwayland-egl1`).
- Not run end to end: the current `deploy-to-itsu.sh` (clean deploy, profile), `backup-emmc.sh`, `restore-emmc.sh`.
- Open: the board sits at 85-88 C and throttles in both rendering modes; after 32 h the renderer grew to 1.2 GB and the 2 GB board filled its swap (cause not found, `/tmp/memlog.sh` on the board logs it).
