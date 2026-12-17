"""Id Factory camera API: user list and heartbeat behaviour of the dashboard server."""

import uuid

from server.tests.test_camera_pairing import paired


def person(user_id, **extra):
    fp = {"version": 9, "features_type": 0, "flags": 3, "adaptive_descriptor_nomask": [5] * 515}
    return {"user_id": user_id, "name": f"P{user_id}", "faceprints": fp, **extra}


def assign(client, device, users):
    return client.post(f"/devices/{device}/users", json=users)


def test_users_filler_when_door_is_empty(client, monkeypatch):
    from server import config
    monkeypatch.setattr(config, "SEED_DOOR_USERS", False)
    _, data, headers = paired(client)
    users = client.get(f"/devices/{data['device']}/users", headers=headers).json()
    assert list(users) == ["__itsu_empty__"]
    assert users["__itsu_empty__"]["user_id"] == -1 and users["__itsu_empty__"]["active"] is False


def test_users_face_only_keys_card_keys_and_tombstones(client, monkeypatch):
    from server import config
    monkeypatch.setattr(config, "SEED_DOOR_USERS", False)
    _, face, fh = paired(client, device_mode="face_only")
    assert assign(client, face["device"], {"111": person(1), "222": person(2)}).status_code == 200
    assert set(client.get(f"/devices/{face['device']}/users", headers=fh).json()) == {"F1", "F2"}

    assign(client, face["device"], {"111": person(1)})   # person 2 removed
    users = client.get(f"/devices/{face['device']}/users", headers=fh).json()
    assert users["F2"]["active"] is False and users["F1"]["active"] is True

    _, card, ch = paired(client, serial="00000000aaaaaaaa", device_mode="card_only")
    assert set(client.get(f"/devices/{card['device']}/users", headers=ch).json()) == {"111", "222"}


def test_users_upload_is_validated(client):
    _, data, _ = paired(client)
    bad = person(1)
    bad["faceprints"]["adaptive_descriptor_nomask"] = [1] * 512
    r = assign(client, data["device"], {"x": bad})
    assert r.status_code == 422 and "515" in r.json()["detail"]
    too_big = person(1)
    too_big["faceprints"]["adaptive_descriptor_nomask"][0] = 2000
    assert assign(client, data["device"], {"x": too_big}).status_code == 422


def test_removed_device_gets_403_on_users_410_on_status(client):
    _, data, headers = paired(client)
    client.delete(f"/devices/{data['device']}")
    r = client.get(f"/devices/{data['device']}/users", headers=headers)
    assert r.status_code == 403 and r.json() == {"detail": "Device removed"}
    assert client.post(f"/devices/{data['device']}/status", headers=headers, json={}).status_code == 410


def test_heartbeat_reports_rejected_events_and_trims_metadata(client):
    _, data, headers = paired(client)
    url = f"/devices/{data['device']}/status"
    good = {"event_id": str(uuid.uuid4()), "type": "access_granted", "ts": "2026-12-17T10:00:00Z"}
    bad = [{**good, "event_id": "no-es-uuid"}, {**good, "event_id": str(uuid.uuid4()), "type": ""}, "x"]
    meta = {"user_count": 4, "secret_key": "nope", "events": [good, *bad]}
    r = client.post(url, headers=headers, json={"status": "online", "metadata": meta}).json()
    assert r["rejected_count"] == 3
    assert [e["reason"] for e in r["rejected_events"]] == ["EVENT_ID_INVALID", "TYPE_INVALID", "NOT_AN_OBJECT"]
    assert client.get(f"/devices/{data['device']}").json()["metadata"] == {"user_count": 4}
    assert len(client.get(f"/devices/{data['device']}/events").json()) == 1


def test_heartbeat_event_limit_and_invalid_body(client):
    _, data, headers = paired(client)
    url = f"/devices/{data['device']}/status"
    many = [{"event_id": str(uuid.uuid4()), "type": "x"} for _ in range(502)]
    r = client.post(url, headers=headers, json={"metadata": {"events": many}}).json()
    assert r["dropped_count"] == 2
    assert client.post(url, headers=headers, content="[]").status_code == 400
    assert client.post(url, headers=headers, json={"status": "x" * 30}).status_code == 200
    assert client.get(f"/devices/{data['device']}").json()["status"] == "unknown"
