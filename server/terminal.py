"""Terminal routes: GET /devices/{id}/users and POST /devices/{id}/status.

Id Factory camera API sections 4, 6 and 7. A removed terminal gets 410 on the
heartbeat forever (the only code that orders a wipe) and 403 on the user list.
"""

import json
import sqlite3

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from server import auth, db, ingest, timeutil, userlist

_NO_STORE = {"Cache-Control": "no-store"}
_REMOVED = ("suspended", "revoked_ack")


def register(app):
    @app.get("/devices/{device_id}/users")
    def get_device_users(device_id: str, device: sqlite3.Row = Depends(auth.device_auth),
                         conn: sqlite3.Connection = Depends(db.get_db)):
        """Full replacement list for this terminal's door. Never {} and never partial."""
        if device["state"] in _REMOVED:
            raise HTTPException(403, "Device removed")
        door = (device["customer_id"], device["site_id"], device["door_id"])
        try:
            users = userlist.build_user_list(conn, door, device["device_mode"])
        except userlist.TooManyUsers:
            raise HTTPException(503, "Service temporarily unavailable; try again")
        return JSONResponse(users, headers=_NO_STORE)

    @app.post("/devices/{device_id}/status")
    async def post_status(device_id: str, request: Request,
                          device: sqlite3.Row = Depends(auth.device_auth),
                          conn: sqlite3.Connection = Depends(db.get_db)):
        """Heartbeat with metadata and events. Tolerant body, strict event checks."""
        if device["state"] in _REMOVED:
            if device["state"] == "suspended":
                conn.execute("UPDATE devices SET state = 'revoked_ack' WHERE device_id = ?", (device_id,))
                conn.commit()
            raise HTTPException(410, "Device removed")
        raw = await request.body()
        if len(raw) > ingest.MAX_BODY_BYTES:
            raise HTTPException(413, "Request too large")
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise HTTPException(400, "Invalid JSON")

        state = body.get("status")
        state = state if isinstance(state, str) and 0 < len(state) <= 20 else "unknown"
        metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
        events = metadata.get("events")
        meta = ingest.clean_metadata(metadata)
        meta_json = json.dumps(meta, separators=(",", ":"))
        now = timeutil.now_ts()

        conn.execute("UPDATE devices SET last_seen_at = ?, status = ?, metadata = ?, ip_address = ? "
                     "WHERE device_id = ?", (now, state, meta_json, auth.client_ip(request), device_id))
        conn.execute("INSERT INTO status_history (device_id, ts, status, metadata) VALUES (?, ?, ?, ?)",
                     (device_id, now, state, meta_json))
        rejected, dropped = ingest.ingest_events(conn, device_id, events, now)
        from server import config
        conn.execute(
            """DELETE FROM status_history WHERE device_id = ?
                 AND id NOT IN (SELECT id FROM status_history WHERE device_id = ? ORDER BY id DESC LIMIT ?)""",
            (device_id, device_id, config.STATUS_HISTORY_LIMIT))
        conn.commit()

        result = {"ok": True, "server_time": now}
        if rejected:
            result.update(rejected_count=len(rejected), rejected_events=rejected[:20])
        if dropped:
            result["dropped_count"] = dropped
        return JSONResponse(result, headers=_NO_STORE)
