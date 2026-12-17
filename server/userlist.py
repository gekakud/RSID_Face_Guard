"""The user list a terminal downloads, plus demo seeding of new doors."""

import json
import logging
import os
from datetime import timedelta

from server import config, people, timeutil

log = logging.getLogger("server.userlist")

MAX_USERS_PER_DOOR = 1000


class TooManyUsers(Exception):
    """The door holds more people than one list may carry (served as 503)."""


def load_default_template():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), config.DEFAULT_USER_DB_FILE)
    try:
        with open(path, "r") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as exc:
        log.error("Failed loading default template %s: %s", path, exc)
        return {}


def seed_door_if_empty(conn, door):
    """Demo convenience: give a door that never had people the template ones (no commit)."""
    if not config.SEED_DOOR_USERS:
        return
    if conn.execute("SELECT 1 FROM people WHERE customer_id = ? AND site_id = ? AND door_id = ? LIMIT 1",
                    door).fetchone():
        return
    try:
        entries = people.parse_upload(load_default_template())
    except ValueError as exc:
        log.error("Default user template is invalid, door not seeded: %s", exc)
        return
    people.replace_door_users(conn, door, entries)


def build_user_list(conn, door, mode):
    """The JSON for GET /devices/{id}/users: full set, tombstones, never empty."""
    rows = conn.execute(
        "SELECT * FROM people WHERE customer_id = ? AND site_id = ? AND door_id = ? ORDER BY user_id",
        door).fetchall()
    if len(rows) > MAX_USERS_PER_DOOR:
        raise TooManyUsers()
    cutoff = timeutil.to_ts(timeutil.utcnow() - timedelta(seconds=people.TOMBSTONE_SEC))
    out = {}
    for r in rows:
        if r["removed_at"] and r["removed_at"] < cutoff:
            continue
        key = f"F{r['user_id']}" if mode == "face_only" else r["badge"]
        if not key:
            continue
        out[key] = {"user_id": r["user_id"], "name": r["name"], "active": r["removed_at"] is None,
                    "permission_level": r["permission_level"], "faceprints": json.loads(r["faceprints"])}
    if not out:
        out[people.FILLER_KEY] = {
            "user_id": -1, "name": "", "active": False, "permission_level": "User",
            "faceprints": {"version": 9, "features_type": 0, "flags": 3,
                           "adaptive_descriptor_nomask": [0] * 515}}
    return out
