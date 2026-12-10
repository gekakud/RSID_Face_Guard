#!/bin/bash
# Image the ITSU CM5 eMMC exposed by `rpiboot -d mass-storage-gadget64` (Linux).
#   usage: backup-emmc.sh <disk, e.g. /dev/sdb> <output dir>
# Refuses anything but the CM5 USB gadget. Verifies the image with sha256.
set -euo pipefail
[[ $EUID -eq 0 ]] || exec sudo "$0" "$@"

DISK=${1:?usage: $0 <disk> <output dir>}
OUTDIR=${2:?usage: $0 <disk> <output dir>}
[[ $DISK == /dev/* ]] || DISK=/dev/$DISK
[[ -b $DISK ]] || { echo "not a block device: $DISK"; exit 1; }
[[ -d $OUTDIR ]] || { echo "no such dir: $OUTDIR"; exit 1; }

MODEL=$(lsblk -dn -o MODEL "$DISK" | xargs)
TRAN=$(lsblk -dn -o TRAN "$DISK" | xargs)
BYTES=$(blockdev --getsize64 "$DISK")
echo "disk: $DISK  model: $MODEL  bus: $TRAN  bytes: $BYTES"
[[ $TRAN == usb ]] || { echo "REFUSE: not a USB disk"; exit 1; }
[[ $MODEL == "Raspberry Pi multi-function USB device" ]] || { echo "REFUSE: not the CM5 gadget"; exit 1; }
(( BYTES > 0 && BYTES <= 128000000000 )) || { echo "REFUSE: size not eMMC-like"; exit 1; }
FREE=$(df -B1 --output=avail "$OUTDIR" | tail -1)
(( FREE > BYTES + 1000000000 )) || { echo "REFUSE: not enough free space in $OUTDIR"; exit 1; }

for p in $(lsblk -ln -o MOUNTPOINT "$DISK" | grep -v '^$' || true); do umount "$p"; done

OUT="$OUTDIR/itsu-emmc-$(date +%Y%m%d-%H%M).img"
echo "writing $OUT"
dd if="$DISK" of="$OUT" bs=4M iflag=fullblock conv=fsync status=progress
sync

echo "verifying (reads the disk and the image once each)..."
A=$(sha256sum "$DISK" | cut -d' ' -f1)
B=$(sha256sum "$OUT" | cut -d' ' -f1)
[[ $A == "$B" ]] || { echo "MISMATCH: disk $A image $B"; exit 1; }
echo "$A  $(basename "$OUT")" > "$OUT.sha256"
echo "OK: $OUT ($BYTES bytes) sha256 $A"
