#!/bin/bash
# Write an image back to the ITSU CM5 eMMC exposed by `rpiboot -d mass-storage-gadget64` (Linux).
#   usage: restore-emmc.sh <disk, e.g. /dev/sdb> <image.img>
# Refuses anything but the CM5 USB gadget. Asks to type "yes". Verifies after the write.
set -euo pipefail
[[ $EUID -eq 0 ]] || exec sudo "$0" "$@"

DISK=${1:?usage: $0 <disk> <image.img>}
IMG=${2:?usage: $0 <disk> <image.img>}
[[ $DISK == /dev/* ]] || DISK=/dev/$DISK
[[ -b $DISK ]] || { echo "not a block device: $DISK"; exit 1; }
[[ -f $IMG ]] || { echo "no such image: $IMG"; exit 1; }

MODEL=$(lsblk -dn -o MODEL "$DISK" | xargs)
TRAN=$(lsblk -dn -o TRAN "$DISK" | xargs)
BYTES=$(blockdev --getsize64 "$DISK")
SIZE=$(stat -c %s "$IMG")
echo "disk: $DISK  model: $MODEL  bus: $TRAN  bytes: $BYTES"
echo "image: $IMG  bytes: $SIZE"
[[ $TRAN == usb ]] || { echo "REFUSE: not a USB disk"; exit 1; }
[[ $MODEL == "Raspberry Pi multi-function USB device" ]] || { echo "REFUSE: not the CM5 gadget"; exit 1; }
(( BYTES > 0 && BYTES <= 128000000000 )) || { echo "REFUSE: size not eMMC-like"; exit 1; }
(( SIZE <= BYTES )) || { echo "REFUSE: image larger than disk"; exit 1; }

if [[ -f $IMG.sha256 ]]; then
  WANT=$(cut -d' ' -f1 "$IMG.sha256")
  [[ $(sha256sum "$IMG" | cut -d' ' -f1) == "$WANT" ]] || { echo "REFUSE: image does not match its .sha256"; exit 1; }
  echo "image checksum OK"
fi

read -r -p "This ERASES $DISK. Type yes to continue: " ANS
[[ $ANS == yes ]] || { echo "cancelled"; exit 1; }

for p in $(lsblk -ln -o MOUNTPOINT "$DISK" | grep -v '^$' || true); do umount "$p"; done
dd if="$IMG" of="$DISK" bs=4M conv=fsync status=progress
sync

echo "verifying..."
A=$(head -c "$SIZE" "$DISK" | sha256sum | cut -d' ' -f1)
B=$(sha256sum "$IMG" | cut -d' ' -f1)
[[ $A == "$B" ]] || { echo "MISMATCH after write: disk $A image $B"; exit 1; }
echo "OK: restored. Remove SW2, power-cycle the board."
