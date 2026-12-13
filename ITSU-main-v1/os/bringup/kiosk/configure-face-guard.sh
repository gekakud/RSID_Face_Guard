#!/bin/bash
# Adapt the face-guard app's config.py (gekakud/RSID_Face_Guard) to the ITSU V1 board.
# Idempotent; prints what changed. Usage: configure-face-guard.sh [app dir]
#
#   RELAY_PIN 23, active high   K1 is driven by GPIO23 via Q1B (the app's default, GPIO18, is the ITSU buzzer)
#   APPLY_NETWORK_PROFILE off   the app would rewrite NetworkManager and drop the bring-up AP / USB link
# and applies face-guard-itsu.patch (app bug fixes, see its header) unless already applied.
set -e
APP="${1:-$HOME/RSID_Face_Guard}"
PATCH="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)/face-guard-itsu.patch"
# RSID port: the patch's fixes are in the app source now; apply it only to an old checkout.
if [ -f "$PATCH" ] && ! grep -q "_qwebchannel_js" "$APP/gui_web/web_window.py"; then
    git -C "$APP" apply "$PATCH" && echo "face-guard-itsu.patch: applied"
else
    echo "face-guard-itsu.patch: not needed"
fi
python3 - "$APP/config.py" <<'PY'
import re, sys
path = sys.argv[1]
want = {"RELAY_PIN": "23", "RELAY_ACTIVE_LOW": "False", "APPLY_NETWORK_PROFILE": "False",
        "CARD_READER_BACKEND": '"gwiot_uart"'}
src = open(path).read()
for key, val in want.items():
    pat = re.compile(rf"^({key}\s*=\s*)([^#\n]*?)(\s*(#.*)?)$", re.M)
    m = pat.search(src)
    if not m:
        sys.exit(f"{key} not found in {path}")
    if m.group(2).strip() != val:
        print(f"{key}: {m.group(2).strip()} -> {val}")
        src = src[:m.start(2)] + val + src[m.end(2):]
    else:
        print(f"{key}: {val} (already)")
open(path, "w").write(src)
PY
