#!/bin/bash
# Deploy an app package (build-package.sh) to the ITSU board, or roll back.
#   usage: deploy-to-itsu.sh <package.tar.zst> [user@host]
#          deploy-to-itsu.sh --rollback [user@host]
# Clean deploy: only .venv is carried over. The old app is kept as ~/RSID_Face_Guard.old.
# KEEP_DATA=1 also carries over device_identity.json, the user database and datadir.
set -euo pipefail
KEEP_DATA=${KEEP_DATA:-0}

HERE=$(cd "$(dirname "$0")" && pwd)
KIOSK_DIR="$HERE/../bringup/kiosk"
SSH_OPTS=${SSH_OPTS:-"-o BatchMode=yes -o ConnectTimeout=10 -o UserKnownHostsFile=/tmp/itsu_known_hosts -o StrictHostKeyChecking=accept-new"}

if [[ ${1:-} == --rollback ]]; then MODE=rollback; HOST=${2:-itsu@10.0.0.9}
else MODE=deploy; PKG=${1:?usage: $0 <package.tar.zst> [user@host] | --rollback [user@host]}; HOST=${2:-itsu@10.0.0.9}; fi
# shellcheck disable=SC2086
rsh() { ssh $SSH_OPTS "$HOST" "$@"; }

if [[ $MODE == deploy ]]; then
  [[ -f $PKG ]] || { echo "no such package: $PKG"; exit 1; }
  [[ -f $PKG.sha256 ]] && (cd "$(dirname "$PKG")" && sha256sum -c "$(basename "$PKG").sha256")
  echo "== upload"
  rsh 'rm -rf /tmp/rsid-stage /tmp/rsid-deploy; mkdir -p /tmp/rsid-stage /tmp/rsid-deploy'
  zstd -dc "$PKG" | rsh 'tar -x -C /tmp/rsid-stage'
  # shellcheck disable=SC2086
  scp $SSH_OPTS "$KIOSK_DIR/configure-face-guard.sh" "$KIOSK_DIR/face-guard-itsu.patch" "$KIOSK_DIR/itsu-kiosk" "$HOST:/tmp/rsid-deploy/"
fi

echo "== $MODE on $HOST"
rsh bash -s -- "$MODE" "$KEEP_DATA" <<'REMOTE'
set -euo pipefail
MODE=$1
KEEP_DATA=$2
APP=$HOME/RSID_Face_Guard
KEEP=(.venv)
if [ "$KEEP_DATA" = 1 ]; then KEEP+=(user_database_local_dev.json user_database.json datadir device_identity.json); fi

carry() {  # move board-only files and the venv from $1 to $2
  for f in "${KEEP[@]}"; do [ -e "$1/$f" ] && mv "$1/$f" "$2/$f"; done; return 0
}

echo "stopping the app"
rm -f ~/.config/itsu-kiosk/app-enabled
pkill -f '[m]ain_web.py' || true
sleep 2

if [ "$MODE" = deploy ]; then
  [ -d /tmp/rsid-stage/RSID_Face_Guard ] || { echo "no staged package"; exit 1; }
  rm -rf "$APP.old"
  mv "$APP" "$APP.old"
  mv /tmp/rsid-stage/RSID_Face_Guard "$APP"
  carry "$APP.old" "$APP"
  bash /tmp/rsid-deploy/configure-face-guard.sh "$APP"
  # GPU default: kiosk script with the GPU switch, and the Qt Wayland EGL library.
  [ -f ~/itsu-kiosk/itsu-kiosk.orig ] || cp ~/itsu-kiosk/itsu-kiosk ~/itsu-kiosk/itsu-kiosk.orig
  cp /tmp/rsid-deploy/itsu-kiosk ~/itsu-kiosk/itsu-kiosk
  rm -f ~/.config/itsu-kiosk/gpu
  dpkg -s libwayland-egl1 >/dev/null 2>&1 || sudo apt-get -o Acquire::http::Proxy=false -o Acquire::https::Proxy=false install -y libwayland-egl1
  cat "$APP/VERSION"
else
  [ -d "$APP.old" ] || { echo "no $APP.old to roll back to"; exit 1; }
  rm -rf "$APP.new"
  mv "$APP" "$APP.new"
  mv "$APP.old" "$APP"
  carry "$APP.new" "$APP"
  mv "$APP.new" "$APP.old"
  echo "rolled back"
fi

touch ~/.config/itsu-kiosk/app-enabled
echo "restarting the kiosk session"
pkill -x labwc || true
REMOTE

echo "== wait for the app"
sleep 45
rsh 'pgrep -a -f "[m]ain_web.py" | cut -c1-70; cd ~/RSID_Face_Guard && grep -E "Device configured|FaceAuthenticator connected|Traceback|ERROR" face_guard.log | tail -6 | cut -c1-140; vcgencmd get_throttled'
