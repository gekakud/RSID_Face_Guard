#!/bin/bash
# Customize a Raspberry Pi OS (Trixie) .img in place for ITSU bring-up (macOS).
#   usage: prepare-image.sh <raspios.img> [ssh-pubkey-file]
# Writes firstboot/user-data into bootfs, switches CM5 USB-C (dwc2) to
# peripheral so the USB Ethernet gadget works, and sets the Wi-Fi regdomain.
set -euo pipefail

IMG=${1:?usage: $0 <raspios.img> [ssh-pubkey-file]}
PUBKEY_FILE=${2:-$HOME/.ssh/id_ed25519.pub}
COUNTRY=${COUNTRY:-IL}
HERE=$(cd "$(dirname "$0")" && pwd)

[[ $IMG == *.img ]] || { echo "need a decompressed .img (xz -dk first)"; exit 1; }
[[ -f $PUBKEY_FILE ]] || { echo "ssh pubkey $PUBKEY_FILE not found"; exit 1; }
# keep only "<base64> <comment>" - the template already has the key type
PUBKEY=$(awk '$1=="ssh-ed25519"{print $2" "$3; exit}' "$PUBKEY_FILE")
[[ -n $PUBKEY ]] || { echo "$PUBKEY_FILE is not an ed25519 key"; exit 1; }

DISK=$(hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount "$IMG" | awk 'NR==1{print $1}')
MNT=$(mktemp -d)
cleanup() { umount "$MNT" 2>/dev/null || true; hdiutil detach "$DISK" >/dev/null 2>&1 || true; rmdir "$MNT"; }
trap cleanup EXIT
mount -t msdos "${DISK}s1" "$MNT"

# cloud-init user-data
sed "s|__SSH_PUBKEY__|$PUBKEY|" "$HERE/firstboot/user-data" > "$MNT/user-data"

# CM5: USB-C on this board is the CM5 USB2 OTG port -> device mode for g_ether.
if grep -q '^dtoverlay=dwc2,dr_mode=host$' "$MNT/config.txt"; then
  sed -i '' 's/^dtoverlay=dwc2,dr_mode=host$/dtoverlay=dwc2,dr_mode=peripheral/' "$MNT/config.txt"
fi
grep -q 'dr_mode=peripheral' "$MNT/config.txt" || { echo "config.txt: dwc2 edit failed"; exit 1; }

# Energy-Efficient Ethernet makes the gigabit link flap (up 2-5 s, then down;
# seen 2026-11-08 against a Mac Studio port). Turn it off.
grep -q '^dtparam=eee=off' "$MNT/config.txt" || printf '\n[all]\n# ITSU: EEE makes the gigabit link flap\ndtparam=eee=off\n' >> "$MNT/config.txt"

# RealSense F450 on from boot: GPIO10 high enables its 5V switch (U4), GPIO4 low
# releases reset (Q8A off). At power-on GPIO4's pull-up holds it in reset until then.
grep -q '^gpio=10=' "$MNT/config.txt" || printf '\n[all]\n# ITSU: RealSense F450 5V on (GPIO10) and out of reset (GPIO4 low)\ngpio=10=op,dh\ngpio=4=op,dl\n' >> "$MNT/config.txt"

# Wi-Fi regulatory domain from the very first boot (cmdline.txt is one line).
if ! grep -q 'cfg80211.ieee80211_regdom=' "$MNT/cmdline.txt"; then
  printf '%s cfg80211.ieee80211_regdom=%s\n' "$(tr -d '\n' < "$MNT/cmdline.txt")" "$COUNTRY" > "$MNT/cmdline.txt.new"
  mv "$MNT/cmdline.txt.new" "$MNT/cmdline.txt"
fi

echo "== cmdline.txt";  cat "$MNT/cmdline.txt"
echo "== config.txt [cm5]"; sed -n '/^\[cm5\]/,/^\[/p' "$MNT/config.txt"
echo "== user-data key"; grep -A1 ssh_authorized_keys "$MNT/user-data" | tail -1 | cut -c1-60
sync
echo "OK: $IMG prepared"
