#!/bin/bash
# Write an image to the CM5 eMMC exposed by `rpiboot -d mass-storage-gadget64` (macOS).
#   usage: flash-emmc.sh <diskN> <image.img>
# Refuses anything that is not an external, physical disk <= 128 GB.
# Asks for the admin password via a macOS dialog for the raw write.
set -euo pipefail

DISK=${1:?usage: $0 <diskN> <image.img>}; DISK=${DISK#/dev/}
IMG=${2:?usage: $0 <diskN> <image.img>}
[[ $DISK =~ ^disk[0-9]+$ ]] || { echo "bad disk id: $DISK"; exit 1; }
[[ -f $IMG ]] || { echo "no such image: $IMG"; exit 1; }

INFO=$(diskutil info "/dev/$DISK")
echo "$INFO" | grep -E 'Device / Media Name|Disk Size|Device Location|Virtual|Protocol'
echo "$INFO" | grep -qE 'Device Location:\s+External' || { echo "REFUSE: not external"; exit 1; }
echo "$INFO" | grep -qE 'Virtual:\s+No'               || { echo "REFUSE: virtual disk"; exit 1; }
BYTES=$(echo "$INFO" | sed -nE 's/.*Disk Size:.*\(([0-9]+) Bytes\).*/\1/p')
(( BYTES > 0 && BYTES <= 128000000000 )) || { echo "REFUSE: size $BYTES not eMMC-like"; exit 1; }
(( $(stat -f %z "$IMG") <= BYTES )) || { echo "REFUSE: image larger than disk"; exit 1; }

diskutil unmountDisk "/dev/$DISK"
echo "Writing $IMG -> /dev/r$DISK (password dialog will appear)..."
osascript -e "do shell script \"dd if='$IMG' of=/dev/r$DISK bs=4m && sync\" with administrator privileges"
diskutil eject "/dev/$DISK" || true
echo "DONE: flashed /dev/$DISK"
