"""QR content shape and hardware binding (Id Factory QR v2)."""

import glob
import json
import os

from server.tests.test_camera_pairing import MAC, SERIAL, pair, qr
from qr_scanner.payload import parse_payload

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "docs", "id_factory_API-Itsu-Integration", "03-QR-Codes", "EVG-ITSU-001.txt")


def test_qr_has_same_keys_as_real_sample(client):
    with open(SAMPLE, encoding="utf-8") as f:
        real = json.load(f)
    ours = qr(client, sn=SERIAL, mac=MAC)["payload"]
    assert set(ours) == set(real)
    assert ours["sn"] == SERIAL and ours["mac"] == "026C4AF19C28"
    assert ours["sig"] is None and ours["fmt"] == "itsu-qr" and ours["v"] == 2
    assert parse_payload(json.dumps(ours))["installationId"] == ours["installationId"]


def test_qr_without_hardware_has_no_sn_and_mac(client):
    ours = qr(client)["payload"]
    assert "sn" not in ours and "mac" not in ours


def test_bound_qr_refuses_other_hardware(client):
    inst = qr(client, sn=SERIAL, mac=MAC)
    assert pair(client, inst, serial="00000000ffffffff").status_code == 409
    assert pair(client, inst, mac="11:22:33:44:55:66").status_code == 409
    assert pair(client, inst).status_code == 200


def test_unbound_qr_accepts_any_hardware(client):
    assert pair(client, qr(client), serial="00000000ffffffff").status_code == 200


def test_bad_hardware_fields_are_rejected(client):
    body = {"customer_id": "a", "site_id": "b", "door_id": "c"}
    assert client.post("/installation", json={**body, "sn": "zzz"}).status_code == 422
    assert client.post("/installation", json={**body, "mac": "12"}).status_code == 422
