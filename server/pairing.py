"""POST /installation/pair -- Id Factory camera API, section 3.

No auth: the installationId from the QR is the credential. Errors are always
{"detail": "<string>"}. Failed attempts are rate limited per IP and per
installation, and a paired installation takes at most 5 repeat pairings/hour.
"""

import secrets
import time

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from server import auth, config, db, models, timeutil, userlist
from server.installations import summary
from server.pair_input import (
    FAIL_PER_INSTALLATION_PER_HOUR, FAIL_PER_IP_PER_MIN, REPAIRS_PER_HOUR, Fail, parse,
)

_UPSERT_DEVICE = """INSERT INTO devices
   (device_id, name, customer_id, site_id, door_id, device_mode,
    token_hash, mac, serial, device_type, registered_at, ip_address)
   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
   ON CONFLICT(device_id) DO UPDATE SET
     name=excluded.name, customer_id=excluded.customer_id, site_id=excluded.site_id,
     door_id=excluded.door_id, device_mode=excluded.device_mode,
     token_hash=excluded.token_hash, mac=excluded.mac, device_type=excluded.device_type,
     registered_at=excluded.registered_at, ip_address=excluded.ip_address,
     state='active', suspended_at=NULL, last_seen_at=NULL, status=NULL, metadata=NULL"""


def _count(conn, sql, args):
    return conn.execute(sql, args).fetchone()[0]


def _pair(conn, raw, content_type, ip):
    now = time.time()
    conn.execute("DELETE FROM pair_attempts WHERE at < ?", (now - 3600,))
    conn.commit()
    if _count(conn, "SELECT COUNT(*) FROM pair_attempts WHERE kind='fail' AND ip=? AND at>?",
              (ip, now - 60)) >= FAIL_PER_IP_PER_MIN:
        raise Fail(429, "Too many attempts; wait and scan again", count=False)
    iid, mac, serial = parse(raw, content_type)
    if _count(conn, "SELECT COUNT(*) FROM pair_attempts WHERE kind='fail' AND installation_id=? AND at>?",
              (iid, now - 3600)) >= FAIL_PER_INSTALLATION_PER_HOUR:
        raise Fail(429, "Too many attempts; wait and scan again", iid, count=False)

    token = secrets.token_urlsafe(32)
    stamp = timeutil.now_ts()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        inst = conn.execute("SELECT * FROM installations WHERE installation_id = ?", (iid,)).fetchone()
        if inst is None:
            raise Fail(404, "Installation not found; generate a QR on this server", iid)
        if inst["status"] not in ("pending", "paired"):
            raise Fail(409, "Installation is no longer active; generate a new QR", iid)
        if (inst["hw_serial"] and inst["hw_serial"] != serial) or (inst["hw_mac"] and inst["hw_mac"] != mac):
            raise Fail(409, "Installation is already paired; generate a new QR", iid)
        hardware = conn.execute("SELECT * FROM devices WHERE serial = ?", (serial,)).fetchone()
        replay = inst["status"] == "paired"
        if replay:
            same = (hardware is not None and hardware["device_id"] == inst["device_id"]
                    and hardware["mac"] == mac)
            if not same:
                raise Fail(409, "Installation is already paired; generate a new QR", iid)
            if hardware["state"] != "active":
                raise Fail(409, "Installation is no longer active; generate a new QR", iid)
            if _count(conn, "SELECT COUNT(*) FROM pair_attempts WHERE kind='repair' AND installation_id=? AND at>?",
                      (iid, now - 3600)) >= REPAIRS_PER_HOUR:
                raise Fail(429, "Too many attempts; wait and scan again", iid, count=False)
            conn.execute("INSERT INTO pair_attempts (installation_id, ip, kind, at) VALUES (?, ?, 'repair', ?)",
                         (iid, ip, now))
        elif hardware is not None and hardware["customer_id"] != inst["customer_id"]:
            raise Fail(409, "Hardware is registered to another customer; contact the administrator", iid)
        mode = inst["device_mode"] or models.DEFAULT_DEVICE_MODE
        device_id = hardware["device_id"] if hardware else secrets.token_hex(12)
        if not replay:
            conn.execute("UPDATE installations SET status = 'replaced' WHERE device_id = ? AND status = 'paired'",
                         (device_id,))
        conn.execute(_UPSERT_DEVICE, (device_id, inst["door_id"], inst["customer_id"], inst["site_id"],
                                      inst["door_id"], mode, auth.hash_token(token), mac, serial,
                                      inst["device_type"], stamp, ip))
        userlist.seed_door_if_empty(conn, (inst["customer_id"], inst["site_id"], inst["door_id"]))
        conn.execute("UPDATE installations SET status='paired', device_id=?, paired_at=? WHERE installation_id=?",
                     (device_id, stamp, iid))
    result = summary(conn.execute("SELECT * FROM installations WHERE installation_id=?", (iid,)).fetchone())
    result.update(device_token=token, heartbeat_interval_sec=config.HEARTBEAT_INTERVAL_SEC)
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


def _handle(raw, content_type, ip):
    conn = db.connect()
    try:
        try:
            return _pair(conn, raw, content_type, ip)
        except Fail as fail:
            if fail.count:
                conn.execute("INSERT INTO pair_attempts (installation_id, ip, kind, at) VALUES (?, ?, 'fail', ?)",
                             (fail.installation_id, ip, time.time()))
                conn.commit()
            return JSONResponse({"detail": fail.detail}, status_code=fail.status,
                                headers={"Cache-Control": "no-store"})
    finally:
        conn.close()


def register(app):
    # Must be registered before GET /installation/{id}, which would otherwise
    # swallow GET /installation/pair as an unknown installation (404).
    @app.api_route("/installation/pair", methods=["GET", "PUT", "PATCH", "DELETE"])
    async def pair_wrong_method():
        return JSONResponse({"detail": "Method not allowed"}, status_code=405,
                            headers={"Cache-Control": "no-store", "Allow": "POST"})

    @app.post("/installation/pair")
    async def pair_installation(request: Request):
        raw = await request.body()
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        return await run_in_threadpool(_handle, raw, content_type, auth.client_ip(request))
