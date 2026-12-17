#!/usr/bin/env python3
"""Live check of the Itsu Middleware camera API: pair, users, heartbeat, error cases.

Run from the project root:
    .venv/bin/python -m id_factory_server_client.check_api [--qr N] [--repair]

The token is saved in id_factory_server_client/state.json so repeat runs do not
re-pair (limit: 5 re-pairings per hour). --repair forces a new pairing.
"""

import argparse
import json
import os

import requests

from id_factory_server_client.client import (
    ApiError, ItsuClient, check_faceprints, load_qr, make_event,
)

HERE = os.path.dirname(os.path.abspath(__file__))
QR_DIR = os.path.join(os.path.dirname(HERE), "docs", "id_factory_API-Itsu-Integration", "03-QR-Codes")
STATE = os.path.join(HERE, "state.json")

_results = []


def report(name, ok, info=""):
    _results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {info}")


def expect_status(name, func, status):
    try:
        func()
        report(name, False, f"expected {status}, got success")
    except ApiError as exc:
        report(name, exc.status == status, f"-> {exc}")


def load_state(installation_id):
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
        return data if data.get("installationId") == installation_id else None
    except (OSError, ValueError):
        return None


def save_state(data):
    fd = os.open(STATE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qr", type=int, default=1, help="QR number from 03-QR-Codes")
    ap.add_argument("--repair", action="store_true", help="force a new pairing")
    args = ap.parse_args()

    qr = load_qr(os.path.join(QR_DIR, f"EVG-ITSU-{args.qr:03d}.txt"))
    base = qr["serverLink"]
    client = ItsuClient(base)
    print(f"Server {base}  installation {qr['installationId']}  sn {qr['sn']}  mac {qr['mac']}")

    # 1. pair, or reuse the saved token
    saved = None if args.repair else load_state(qr["installationId"])
    if saved:
        client.device_id, client.token = saved["device"], saved["device_token"]
        print(f"Reusing saved pairing, device {client.device_id}")
    else:
        try:
            data = client.pair(qr["installationId"], qr["mac"], qr["sn"])
        except ApiError as exc:
            report("pair", False, str(exc))
            return 1
        save_state({"installationId": qr["installationId"], "device": data["device"],
                    "device_token": data["device_token"]})
        keys = {k: data.get(k) for k in ("status", "device_mode", "venue", "gate",
                                          "customer", "heartbeat_interval_sec", "network_profile")}
        report("pair", True, json.dumps(keys))

    # 2. users
    users = {}
    try:
        users = client.get_users()
        problems = check_faceprints(users)
        report("users", isinstance(users, dict) and bool(users) and not problems,
               f"count={len(users)} filler={'__itsu_empty__' in users} problems={problems[:3]}")
        for key, u in list(users.items())[:5]:
            print(f"    {key}: user_id={u.get('user_id')} name={u.get('name')!r} active={u.get('active')}")
    except ApiError as exc:
        report("users", False, str(exc))

    # 3. heartbeat: good event, same event again, bad event_id
    good = make_event("access_granted", user_id=1, method="face")
    meta = {"app_version": "face-guard", "device_type": "F455", "user_count": len(users),
            "camera_available": True, "relay_available": True}
    try:
        r = client.post_status("online", {**meta, "events": [good]})
        report("heartbeat", r.get("ok") is True and "rejected_count" not in r, json.dumps(r))
        r = client.post_status("online", {**meta, "events": [good]})
        report("heartbeat resend same event_id", r.get("ok") is True, json.dumps(r))
        r = client.post_status("online", {**meta, "events": [{**good, "event_id": "no-es-uuid"}]})
        report("heartbeat bad event_id is reported", r.get("rejected_count") == 1, json.dumps(r))
    except ApiError as exc:
        report("heartbeat", False, str(exc))

    # 4. error cases without side effects
    bad = ItsuClient(base, client.device_id, "unknown-token")
    expect_status("users bad token", bad.get_users, 401)
    expect_status("status bad token", bad.post_status, 401)
    r = requests.get(f"{base}/devices/{client.device_id}/users", timeout=10)
    report("users no auth", r.status_code == 401, f"-> {r.status_code} {r.text[:80]}")
    r = requests.get(f"{base}/installation/pair", timeout=10)
    report("pair wrong method", r.status_code == 405, f"-> {r.status_code}")
    r = requests.post(f"{base}/installation/pair", data="x", headers={"Content-Type": "text/plain"}, timeout=10)
    report("pair wrong content-type", r.status_code == 415, f"-> {r.status_code}")
    expect_status("pair unknown installation",
                  lambda: ItsuClient(base).pair("0" * 22 + "ee", qr["mac"], qr["sn"]), 404)

    print(f"\n{sum(_results)}/{len(_results)} checks passed")
    return 0 if all(_results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
