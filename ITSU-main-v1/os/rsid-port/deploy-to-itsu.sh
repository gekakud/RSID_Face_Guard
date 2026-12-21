#!/bin/bash
# Deploy an app package (build-package.sh) to the ITSU board: stop, remove, copy, start.
#   usage: deploy-to-itsu.sh <package.tar.zst> [user@host]
# Wipes ~/RSID_Face_Guard (device identity and user data too) but keeps its .venv.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
PKG=${1:?usage: $0 <package.tar.zst> [user@host]}
HOST=${2:-itsu@10.0.0.9}
SSH_OPTS=${SSH_OPTS:-"-o BatchMode=yes -o ConnectTimeout=10 -o UserKnownHostsFile=/tmp/itsu_known_hosts -o StrictHostKeyChecking=accept-new"}
# shellcheck disable=SC2086
rsh() { ssh $SSH_OPTS "$HOST" "$@"; }

EXTRAS=("$HERE/apply-profile.py" "$HERE/itsu.profile" "$HERE/../bringup/kiosk/itsu-kiosk")
for f in "$PKG" "${EXTRAS[@]}"; do [[ -f $f ]] || { echo "missing: $f"; exit 1; }; done
[[ -f $PKG.sha256 ]] && (cd "$(dirname "$PKG")" && sha256sum -c "$(basename "$PKG").sha256")

echo "== upload"
rsh 'rm -rf /tmp/rsid-stage /tmp/rsid-deploy; mkdir -p /tmp/rsid-stage /tmp/rsid-deploy'
zstd -dc "$PKG" | rsh 'tar -m -x -C /tmp/rsid-stage'
# shellcheck disable=SC2086
scp -q $SSH_OPTS "${EXTRAS[@]}" "$HOST:/tmp/rsid-deploy/"

echo "== deploy on $HOST"
rsh bash -s <<'REMOTE'
set -euo pipefail
APP=$HOME/RSID_Face_Guard
D=/tmp/rsid-deploy

echo "stop the app"
rm -f ~/.config/itsu-kiosk/app-enabled
pkill -f '[m]ain_web.py' || true
sleep 2

echo "remove the old app (keep .venv)"
[ -d "$APP/.venv" ] || { echo "no $APP/.venv on the board"; exit 1; }
[ -d /tmp/rsid-stage/RSID_Face_Guard ] || { echo "no staged package"; exit 1; }
mv "$APP/.venv" ~/.rsid-venv
rm -rf "$APP"

echo "copy the new app"
mv /tmp/rsid-stage/RSID_Face_Guard "$APP"
mv ~/.rsid-venv "$APP/.venv"
python3 $D/apply-profile.py "$APP/config.py" $D/itsu.profile
cp $D/itsu-kiosk ~/itsu-kiosk/itsu-kiosk
# bring-up leftovers: standby screen, power logger and memory logs are not part of the product
rm -f ~/itsu-kiosk/kiosk_standby.py ~/itsu-memlog.txt ~/memlogger.py ~/memlogger.out ~/memlog-itsu.csv
if systemctl list-unit-files itsu-powerlog.service 2>/dev/null | grep -q itsu-powerlog; then
  sudo systemctl disable --now itsu-powerlog 2>/dev/null || true
  sudo rm -f /etc/systemd/system/itsu-powerlog.service && sudo systemctl daemon-reload
fi
sudo rm -f ~/itsu-powerlog.sh ~/power-log.txt
rm -f ~/.config/itsu-kiosk/gpu
# the bring-up reader service holds /dev/ttyAMA3, which the app's card reader needs
sudo systemctl disable --now itsu-rfid-beep 2>/dev/null || true
# GPU rendering on native Wayland needs this library; apt's proxy setting on the image is dead
dpkg -s libwayland-egl1 >/dev/null 2>&1 || sudo apt-get -o Acquire::http::Proxy=false -o Acquire::https::Proxy=false install -y libwayland-egl1
rm -rf /tmp/rsid-stage $D
cat "$APP/VERSION"

echo "start (restart the kiosk session)"
touch ~/.config/itsu-kiosk/app-enabled
pkill -x labwc || true
REMOTE

echo "== wait for the app"
sleep 45
rsh 'pgrep -a -f "[m]ain_web.py" | cut -c1-70; grep -E "Device configured|FaceAuthenticator connected|Traceback|ERROR" ~/RSID_Face_Guard/face_guard.log | tail -6 | cut -c1-140; vcgencmd get_throttled'
