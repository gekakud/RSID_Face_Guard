# ITSU board profile: config.py values applied by configure-face-guard.sh on every deploy.
# One KEY=VALUE per line, value is a Python literal. No inline comments. KEY must exist in config.py.

# Install-time fallback only: after pairing, the server's mode overrides it (read once at boot).
# card_only | card_and_face | face_only | time_registry
DEVICE_MODE="card_and_face"

# Gwiot 7941W on UART (/dev/ttyAMA3). Used only in the modes that read cards.
CARD_READER_BACKEND="gwiot_uart"

# K1 relay is on GPIO23, active high. The app default GPIO18 is the ITSU buzzer.
RELAY_PIN=23
RELAY_ACTIVE_LOW=False

# Off: the app would rewrite NetworkManager and drop the bring-up network.
APPLY_NETWORK_PROFILE=False
