"""People assigned to a door: validation and full-replacement upload.

Follows sections 4 and 5 of the Id Factory camera API. A person missing from a
new upload becomes a 24 h tombstone (active: false) instead of vanishing.
"""

import json
import re
from datetime import timedelta

from server import timeutil

FILLER_KEY = "__itsu_empty__"
TOMBSTONE_SEC = 24 * 3600
_FACE_KEY = re.compile(r"^F\d+$")
_FP_KEYS = ("version", "features_type", "flags", "adaptive_descriptor_nomask")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate_faceprints(fp):
    """Return the faceprints reduced to the served keys, or raise ValueError."""
    if not isinstance(fp, dict):
        raise ValueError("faceprints must be an object")
    if fp.get("version") != 9:
        raise ValueError("faceprints.version must be 9")
    if fp.get("features_type") not in (0, 1):
        raise ValueError("faceprints.features_type must be 0 or 1")
    if not _is_int(fp.get("flags")):
        raise ValueError("faceprints.flags must be an integer")
    vec = fp.get("adaptive_descriptor_nomask")
    if not isinstance(vec, list) or len(vec) != 515:
        raise ValueError("adaptive_descriptor_nomask must hold exactly 515 values")
    if any(not _is_int(x) or abs(x) > 1023 for x in vec):
        raise ValueError("adaptive_descriptor_nomask values must be integers within +-1023")
    return {k: fp[k] for k in _FP_KEYS}


def parse_upload(data):
    """Turn {badge_or_F<id>: user_data} into validated entries (ValueError if bad)."""
    if not isinstance(data, dict):
        raise ValueError("users must be a JSON object")
    entries, seen = [], set()
    for key, value in data.items():
        if key == FILLER_KEY:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"{key}: must be an object")
        user_id = value.get("user_id")
        if not _is_int(user_id) or user_id < 0:
            raise ValueError(f"{key}: user_id must be a non-negative integer")
        if user_id in seen:
            raise ValueError(f"{key}: duplicate user_id {user_id}")
        try:
            faceprints = validate_faceprints(value.get("faceprints"))
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
        seen.add(user_id)
        entries.append({
            "user_id": user_id, "name": str(value.get("name") or ""),
            "badge": None if _FACE_KEY.match(key) else key,
            "permission_level": str(value.get("permission_level") or "User"),
            "faceprints": faceprints, "active": bool(value.get("active", True)),
        })
    return entries


def replace_door_users(conn, door, entries):
    """Make `entries` the door's set; anyone missing becomes a tombstone.

    `door` is (customer_id, site_id, door_id). No commit: callers own the transaction.
    """
    now = timeutil.now_ts()
    cutoff = timeutil.to_ts(timeutil.utcnow() - timedelta(seconds=TOMBSTONE_SEC))
    where = "customer_id = ? AND site_id = ? AND door_id = ?"
    conn.execute(f"DELETE FROM people WHERE {where} AND removed_at IS NOT NULL AND removed_at < ?",
                 (*door, cutoff))
    for e in entries:
        conn.execute(
            """INSERT INTO people (customer_id, site_id, door_id, user_id, name, badge,
                                   permission_level, faceprints, removed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(customer_id, site_id, door_id, user_id) DO UPDATE SET
                 name=excluded.name, badge=excluded.badge,
                 permission_level=excluded.permission_level, faceprints=excluded.faceprints,
                 removed_at=CASE WHEN excluded.removed_at IS NULL THEN NULL
                            ELSE COALESCE(people.removed_at, excluded.removed_at) END""",
            (*door, e["user_id"], e["name"], e["badge"], e["permission_level"],
             json.dumps(e["faceprints"], separators=(",", ":")), None if e["active"] else now))
    keep = {e["user_id"] for e in entries}
    removed = 0
    for row in conn.execute(f"SELECT user_id FROM people WHERE {where} AND removed_at IS NULL", door).fetchall():
        if row["user_id"] not in keep:
            conn.execute(f"UPDATE people SET removed_at = ? WHERE {where} AND user_id = ?",
                         (now, *door, row["user_id"]))
            removed += 1
    return {"active": sum(1 for e in entries if e["active"]), "removed": removed}
