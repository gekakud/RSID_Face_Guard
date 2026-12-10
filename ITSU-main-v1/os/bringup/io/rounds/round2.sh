#!/bin/bash
# ITSU IO hands-on round 2: door inputs (redo) + visual touch check; log in /tmp/round2.log
L=/tmp/round2.log; : > $L
log(){ echo "$(date +%T) $*" >> $L; }
title(){ clear; printf '\n\n\033[1;33m%s\033[0m\n' "$1"; shift; for l in "$@"; do printf '%s\n' "$l"; done; echo; }
title "ITSU IO round 2" "" "press POWER (SW1)" "to start"
if ! sudo systemd-inhibit --what=handle-power-key --mode=block itsu-io pwrbtn 900 | grep -q "value 1"; then log "no SW1 in 900 s"; exit; fi
log "start"
title "DOORS (90 s)" "J9-1 to J9-3: IN1" "J9-2 to J9-3: IN2" "" "should show CLOSED:"
sudo itsu-io doors 90 | sed -u -n 's/.*IN1(GPIO6)=\([a-zA-Z]*\)  IN2(GPIO5)=\([a-zA-Z]*\)/IN1 \1  IN2 \2/p' | while read -r l; do echo "  $l"; log "doors: $l"; done
title "TOUCH" "" "draw on the screen" "(40 s)"; sleep 3
cd ~/RSID_Face_Guard && DISPLAY=:0 QT_QPA_PLATFORM=xcb .venv/bin/python /tmp/touchpaint.py 40 2>/dev/null | while read -r l; do log "touch: $l"; done
title "DONE" "" "thanks!"; log "done"; sleep 60
