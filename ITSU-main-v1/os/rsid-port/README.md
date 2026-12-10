# rsid-port: bringing the RSID Face Guard app to ITSU

Our own scripts and notes for the ITSU V1 board. Kept apart from the original `bringup/` files so they can be tracked separately.

## Files
| File | What |
|---|---|
| [backup-emmc.sh](backup-emmc.sh) | Image the board's eMMC to a file on this Pi, then verify with sha256 |
| [restore-emmc.sh](restore-emmc.sh) | Write an image back to the eMMC, then verify |

Both need the board in USB boot mode and refuse any disk that is not the CM5 USB gadget.

## Back up the board
1. Shut the board down. Hold SW2 and power it on, with USB-C connected to this Pi.
2. `sudo rpiboot -d /usr/share/rpiboot/mass-storage-gadget64`
3. Find the disk: `lsblk -d -o NAME,SIZE,TRAN,MODEL`. Look for "Raspberry Pi multi-function USB device", 14.6G.
4. `./backup-emmc.sh /dev/sdX <folder with 16 GB free>`
5. Power-cycle the board without SW2.

## Restore
Same steps 1-3, then `./restore-emmc.sh /dev/sdX <image.img>`. It asks you to type `yes`.

## Backup taken
- 2026-12-10, before any OS change. Only change before it: one SSH key added to user `itsu`. The board ran the original ITSU bring-up image with the app, `itsu-rfid` and `gwiot_uart`.
- Image: `itsu-emmc-20261210-1326.img` (15,634,268,160 bytes), on a Kingston USB stick (ext4, label `itsu-backup`). It is not in git. It is a copy of the whole eMMC.
- sha256: `83d1d189862e5fa66f63ddb3172d5176f8f137177fc57c86ae977b864173479e`. The disk and the image gave the same hash. This is the only copy, so make a second one.

## Notes
- A restore brings back the SSH key for this Pi, since the backup was taken after it was added. Not checked.
- The backup scripts were written and syntax-checked, but only `dd` and `sha256sum` were run by hand. The scripts themselves have not been run end to end.
