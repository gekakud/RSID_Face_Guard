#!/bin/bash
# Restart the app on the ITSU board; the kiosk supervisor starts it again by itself.
#   usage: restart-app.sh [user@host]
# After the start the app scans for the installation QR for 8 s, so show it right away.
set -euo pipefail

HOST=${1:-itsu@10.0.0.9}
SSH_OPTS=${SSH_OPTS:-"-o BatchMode=yes -o ConnectTimeout=10 -o UserKnownHostsFile=/tmp/itsu_known_hosts -o StrictHostKeyChecking=accept-new"}
# shellcheck disable=SC2086
ssh $SSH_OPTS "$HOST" bash -s <<'REMOTE'
set -u
LOG=$HOME/RSID_Face_Guard/face_guard.log
N0=$(wc -l < "$LOG")
pkill -f '[m]ain_web.py' || echo "app was not running"
for _ in $(seq 40); do
    sleep 1
    pgrep -f '[m]ain_web.py' >/dev/null && tail -n +"$((N0 + 1))" "$LOG" | grep -q "FaceAuthenticator connected" && break
done
if pgrep -f '[m]ain_web.py' >/dev/null; then echo "app running"; else echo "app NOT running (kiosk holds the standby screen 2 min after a quick crash)"; fi
tail -n 4 "$LOG" | cut -c1-150
echo "QR window is open for the first 8 s after the start: show the QR now if you need to pair"
REMOTE
