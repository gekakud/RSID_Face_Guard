#!/bin/bash
# ITSU power logger: one line every 0.5 s, fsync'd, so the last line before a reset survives.
# Used for the PoE / power hand-over tests (IO plan: poe, pwr-switch, pwr-usbc).
#   thr   = vcgencmd get_throttled (0x0 = never under-voltage/throttled since boot)
#   ext5v = CM5 5V input measured by its PMIC
#   eth   = eth0 carrier (1 = link up)
# Install on the unit:
#   install -m 755 itsu-powerlog.sh /home/itsu/ && sudo cp itsu-powerlog.service /etc/systemd/system/
#   sudo systemctl daemon-reload && sudo systemctl enable --now itsu-powerlog
# Stop it when the power tests are done (it writes ~10 MB/day to the eMMC):
#   sudo systemctl disable --now itsu-powerlog
F=${1:-/home/itsu/power-log.txt}
echo "# boot $(cat /proc/sys/kernel/random/boot_id) $(date '+%F %T')" >> "$F"
while true; do
  printf '%s up=%s thr=%s ext5v=%s eth=%s\n' "$(date +%T.%2N)" "$(cut -d' ' -f1 /proc/uptime)" \
    "$(vcgencmd get_throttled | cut -d= -f2)" "$(vcgencmd pmic_read_adc EXT5V_V | sed 's/.*=//')" \
    "$(cat /sys/class/net/eth0/carrier 2>/dev/null)" >> "$F"
  sync "$F"; sleep 0.5
done
