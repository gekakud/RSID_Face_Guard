"""Id Factory camera API: pairing behaviour of the dashboard server."""

SERIAL = "5146a08bfdf6f2ed"
MAC = "02:6C:4A:F1:9C:28"


def qr(client, door="d1", **extra):
    body = {"customer_id": "acme", "site_id": "hq", "door_id": door, **extra}
    return client.post("/installation", json=body).json()


def pair(client, inst, serial=SERIAL, mac=MAC):
    return client.post("/installation/pair",
                       json={"installationId": inst["_id"], "mac": mac, "serial": serial})


def paired(client, serial=SERIAL, **extra):
    inst = qr(client, **extra)
    data = pair(client, inst, serial).json()
    return inst, data, {"Authorization": "Bearer " + data["device_token"]}


def test_pair_errors_use_detail_strings_and_no_store(client):
    inst = qr(client)
    r = pair(client, inst, mac="bad")
    assert r.status_code == 422 and r.json() == {"detail": "mac invalid"}
    assert r.headers["cache-control"] == "no-store"
    assert pair(client, inst, serial="0000000000000000").json() == {"detail": "serial invalid"}
    assert client.get("/installation/pair").status_code == 405
    bad_type = client.post("/installation/pair", content="x", headers={"Content-Type": "text/plain"})
    assert bad_type.status_code == 415 and "detail" in bad_type.json()
    big = client.post("/installation/pair", content=b"a" * 3000, headers={"Content-Type": "application/json"})
    assert big.status_code == 413


def test_repair_limit_is_five_per_hour(client):
    inst, _, _ = paired(client)
    for _ in range(5):
        assert pair(client, inst).status_code == 200
    assert pair(client, inst).status_code == 429


def test_failed_attempts_are_rate_limited_per_installation(client):
    missing = {"_id": "0" * 22 + "ee"}
    codes = [pair(client, missing).status_code for _ in range(11)]
    assert codes[:10] == [404] * 10 and codes[10] == 429


def test_hardware_of_another_customer_is_refused(client):
    paired(client)
    other = client.post("/installation", json={"customer_id": "other", "site_id": "s", "door_id": "d"}).json()
    r = pair(client, other)
    assert r.status_code == 409 and "another customer" in r.json()["detail"]


def test_qr_carries_id_factory_fields(client):
    payload = qr(client)["payload"]
    assert payload["fmt"] == "itsu-qr" and payload["v"] == 2 and payload["jti"]


def test_dev_serial_can_be_refused(client, monkeypatch):
    from server import config
    inst = qr(client)
    assert pair(client, inst, serial="dev-x").status_code == 200
    monkeypatch.setattr(config, "ALLOW_DEV_SERIAL", False)
    assert pair(client, qr(client), serial="dev-y").status_code == 422
