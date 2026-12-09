# deploy/

System files that live OUTSIDE the repo on a running device, kept here so a
fresh `git clone` can reproduce them instead of rediscovering them the hard way.

| File | Installs to | Purpose |
|---|---|---|
| `99-realsense-id.rules` | `/etc/udev/rules.d/` | raw USB access for the RealSense ID camera (non-root preview) |
| `50-faceguard-nm.rules` | `/etc/polkit-1/rules.d/` | lets the service (no logind session) join Wi-Fi from a provisioning QR via nmcli |

The systemd unit (`face-guard.service`) and its launcher (`run_service.sh`)
stay in the repo root. See `docs/TERMINAL_BRINGUP.md` sections 4 and 6.2.
