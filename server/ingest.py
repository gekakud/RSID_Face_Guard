"""Heartbeat intake: metadata whitelist and event validation (camera API section 6)."""

import json
import logging
import sqlite3
import uuid
from typing import Any, Dict, List, Tuple

from server import config

log = logging.getLogger("server.ingest")

MAX_EVENTS_PER_CALL = 500
MAX_BODY_BYTES = 2 * 1024 * 1024
META_KEYS = ("app_version", "device_type", "serial_port", "user_count", "camera_available",
             "relay_available", "session_active", "init_mode_active", "auth_in_progress", "storage")
_MAX_META_BYTES = 4096


def _cut(value: Any, depth: int = 0):
    """Keep scalars (strings cut at 256) and one level of dict; drop the rest."""
    if isinstance(value, str):
        return value[:256]
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    if isinstance(value, dict) and depth == 0:
        return {str(k)[:64]: _cut(v, 1) for k, v in list(value.items())[:16]
                if isinstance(v, (str, bool, int, float)) or v is None}
    return None


def clean_metadata(meta: Dict[str, Any]) -> Dict[str, Any]:
    """Only the documented keys survive; the whole thing stays under 4 KiB."""
    out = {k: _cut(meta[k]) for k in META_KEYS if k in meta and _cut(meta[k]) is not None}
    while out and len(json.dumps(out, separators=(",", ":"))) > _MAX_META_BYTES:
        out.popitem()
    return out


def _is_uuid(value: Any) -> bool:
    try:
        uuid.UUID(value)
        return isinstance(value, str)
    except (ValueError, AttributeError, TypeError):
        return False


def ingest_events(conn: sqlite3.Connection, device_id: str, events: Any,
                  received_at: str) -> Tuple[List[dict], int]:
    """Store the well-formed events. Returns (rejected, dropped_count).

    Repeats are ignored by event_id. Malformed events are NOT stored and are
    reported back so the device can see it lost them.
    """
    if not isinstance(events, list) or not events:
        return [], 0
    rejected: List[dict] = []
    dropped = 0
    inserted = False
    for index, ev in enumerate(events):
        if not isinstance(ev, dict):
            rejected.append({"index": index, "event_id": "", "reason": "NOT_AN_OBJECT"})
            continue
        event_id, event_type = ev.get("event_id"), ev.get("type")
        if not _is_uuid(event_id):
            shown = "" if event_id is None else str(event_id)[:64]
            rejected.append({"index": index, "event_id": shown, "reason": "EVENT_ID_INVALID"})
            continue
        if not isinstance(event_type, str) or not 0 < len(event_type) <= 64:
            rejected.append({"index": index, "event_id": event_id, "reason": "TYPE_INVALID"})
            continue
        if index >= MAX_EVENTS_PER_CALL:
            dropped += 1
            continue
        ts = ev.get("ts") if isinstance(ev.get("ts"), str) and ev.get("ts") else received_at
        data = {k: v for k, v in ev.items() if k not in ("event_id", "ts", "type")}
        conn.execute(
            """INSERT OR IGNORE INTO events (event_id, device_id, ts, received_at, type, data)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (event_id, device_id, ts, received_at, event_type,
             json.dumps(data, separators=(",", ":")) if data else None))
        inserted = True
    if inserted:
        conn.execute(
            """DELETE FROM events WHERE device_id = ?
                 AND id NOT IN (SELECT id FROM events WHERE device_id = ? ORDER BY id DESC LIMIT ?)""",
            (device_id, device_id, config.EVENTS_LIMIT))
    if rejected or dropped:
        log.warning("device %s: %d event(s) rejected, %d dropped", device_id, len(rejected), dropped)
    return rejected, dropped
