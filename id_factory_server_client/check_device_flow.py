#!/usr/bin/env python3
"""Run the REAL device code (pair, users sync, heartbeat) against the server in a QR.

Run from the project root:
    .venv/Scripts/python.exe -m id_factory_server_client.check_device_flow [--qr N] [--repair]

Uses a different QR than check_api (default 2) so hardware ids do not clash (409).
The identity is saved in id_factory_server_client/device_state_<N>.json so re-runs
do not re-pair (limit: 5 re-pairings per hour).
"""

import argparse
import json
import os
from dataclasses import asdict

from id_factory_server_client.check_api import QR_DIR, HERE

_results = []


def report(name, ok, info=""):
    _results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {info}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qr", type=int, default=2, help="QR number from 03-QR-Codes")
    ap.add_argument("--repair", action="store_true", help="force a new pairing")
    args = ap.parse_args()

    with open(os.path.join(QR_DIR, f"EVG-ITSU-{args.qr:03d}.txt"), encoding="utf-8") as f:
        qr = json.load(f)
    # The board serial comes from the QR on a PC; must be set before importing provisioning.
    os.environ["DEVICE_SERIAL_OVERRIDE"] = qr["sn"]

    from db.remote_provider import RemoteUserDataProvider
    from observability import events
    from observability.events import EventType
    from provisioning import client
    from provisioning.identity import DeviceIdentity

    state = os.path.join(HERE, f"device_state_{args.qr:03d}.json")
    print(f"Server {qr['serverLink']}  installation {qr['installationId']}  serial {qr['sn']}")

    # 1. pair, or reuse the saved identity
    identity = None
    if not args.repair and os.path.exists(state):
        with open(state, encoding="utf-8") as f:
            identity = DeviceIdentity(**json.load(f))
        print(f"Reusing saved identity, device {identity.device_id}")
    else:
        try:
            identity = client.pair(qr)
        except client.RegistrationError as exc:
            report("pair", False, str(exc))
            return 1
        fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(identity), f, indent=2)
        report("pair", True, f"device={identity.device_id} mode={identity.device_mode!r} "
                             f"door={identity.door_id} interval={identity.heartbeat_interval_sec}s mac={identity.mac}")

    # 2. users sync through the real provider
    users = RemoteUserDataProvider(identity).load_all()
    sync_events = [e["type"] for e in events.snapshot()]
    report("users", "db_sync_ok" in sync_events,
           f"count={len(users)} filler={'__itsu_empty__' in users} events={sync_events}")
    for key, u in list(users.items())[:5]:
        fp = u["faceprints"]
        print(f"    {key}: user_id={u['user_id']} name={u['name']!r} active={u['active']} "
              f"v={fp['version']} len={len(fp['adaptive_descriptor_nomask'])}")

    # 3. heartbeat carrying the buffered events (incl. the sync event above)
    events.emit(EventType.ACCESS_GRANTED,
                user_id=1, method="face")
    pending = events.snapshot()
    meta = {"app_version": "face-guard", "device_type": "F455", "user_count": len(users),
            "camera_available": False, "relay_available": False, "events": pending}
    try:
        ok = client.post_status(identity, "online", meta)
        report("heartbeat", ok, f"events_sent={len(pending)}")
    except client.DeviceRevokedError:
        report("heartbeat", False, "410 device removed")

    print(f"\n{sum(_results)}/{len(_results)} checks passed")
    return 0 if all(_results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
