#!/bin/bash
# ITSU IO hands-on round 1: shown full-screen on the round panel, results logged to /tmp/round1.log
L=/tmp/round1.log; : > $L
log(){ echo "$(date +%T) $*" >> $L; }
title(){ clear; printf '\n\n\033[1;33m%s\033[0m\n' "$1"; shift; for l in "$@"; do printf '%s\n' "$l"; done; echo; }
TS=/dev/input/$(basename "$(dirname "$(dirname "$(grep -l 'ft5x06' /sys/class/input/event*/device/name | head -1)")")")

# 0. power button starts the round (logind is inhibited and the device grabbed: no shutdown)
title "ITSU IO round 1" "" "press the POWER" "button (SW1)" "to start"
log "waiting for SW1"
if sudo systemd-inhibit --what=handle-power-key --mode=block itsu-io pwrbtn 600 | grep -q "value 1"; then
  log "pwrbtn: KEY_POWER press seen"; title "SW1 OK" "starting..."; sleep 2
else log "pwrbtn: no press in 600 s"; title "no button press" "seen - giving up"; sleep 30; exit; fi

title "1/5 BUZZER" "" "3 beeps"; sleep 1
for i in 1 2 3; do sudo itsu-io buzzer 2700 700 >/dev/null; sleep 0.7; done; log "buzzer: 3 beeps played"; sleep 1.5

title "2/5 RELAY K1" "" "3 clicks"; sleep 1
sudo itsu-io relay click >/dev/null; log "relay: 3 clicks done"; sleep 1

title "3/5 LEDs" "" "D2 blinks FAST" "then D1 blinks SLOW"
sudo itsu-io leds >/dev/null; log "leds: done"

title "4/5 TOUCH" "" "tap near the edge:" "  TOP, RIGHT," "  BOTTOM, LEFT" "" "(25 s)"
log "touch: start ($TS)"
sudo timeout 25 evtest "$TS" 2>/dev/null | grep --line-buffered -E "ABS_MT_POSITION_[XY]|BTN_TOUCH\), value 1" | while read -r l; do log "touch: $l"; done

title "5/5 DOORS" "" "short J9-1 to J9-3," "then J9-2 to J9-3" "" "(40 s)"
sudo itsu-io doors 40 | sed -u -n 's/.*IN1(GPIO6)=\([a-zA-Z]*\)  IN2(GPIO5)=\([a-zA-Z]*\)/IN1 \1  IN2 \2/p' | while read -r l; do echo "  $l"; log "doors: $l"; done

title "BONUS: buzzer sweep" "which is loudest?"
for f in 1000 1500 2000 2500 2700 3000 3500 4000 4500; do echo "  $f Hz"; sudo itsu-io buzzer $f 700 >/dev/null; sleep 0.4; done
log "sweep: done"
title "DONE" "" "answer in the" "checklist" ; log "round done"; sleep 120
