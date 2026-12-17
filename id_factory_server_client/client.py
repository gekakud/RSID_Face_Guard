"""Thin client for the 3 camera routes of the Itsu Middleware. No project imports."""

import json
import re
import uuid
from datetime import datetime, timezone

import requests

TIMEOUT_SEC = 10


class ApiError(Exception):
    """Non-2xx answer. Logic must use .status, never the detail text."""

    def __init__(self, status, detail):
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status
        self.detail = detail


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_mac(mac):
    """'026C4AF19C28' -> '02:6C:4A:F1:9C:28'."""
    raw = re.sub(r"[^0-9A-Fa-f]", "", mac)
    if len(raw) != 12:
        raise ValueError(f"bad mac: {mac}")
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2)).upper()


def load_qr(path):
    with open(path, encoding="utf-8") as f:
        qr = json.load(f)
    for key in ("installationId", "deviceType", "serverLink"):
        if not isinstance(qr.get(key), str) or not qr[key].strip():
            raise ValueError(f"QR field {key} missing")
    return qr


def _raise_for(resp):
    if 200 <= resp.status_code < 300:
        return
    try:
        body = resp.json()
        detail = body.get("detail") or body
    except (ValueError, AttributeError):
        detail = resp.text[:200]
    raise ApiError(resp.status_code, detail)


class ItsuClient:
    def __init__(self, base_url, device_id=None, token=None, timeout=TIMEOUT_SEC):
        self.base = base_url.rstrip("/")
        self.device_id = device_id
        self.token = token
        self.timeout = timeout

    def _auth(self):
        return {"Authorization": f"Bearer {self.token}"}

    def pair(self, installation_id, mac, serial):
        """POST /installation/pair. Stores device_id and token on this client."""
        resp = requests.post(
            f"{self.base}/installation/pair",
            json={"installationId": installation_id, "mac": format_mac(mac), "serial": serial},
            timeout=self.timeout, allow_redirects=False,
        )
        _raise_for(resp)
        data = resp.json()
        if (data.get("status") != "paired" or data.get("_id") != installation_id
                or not data.get("device") or not data.get("device_token")):
            raise ApiError(resp.status_code, f"unexpected pair response: {list(data)}")
        self.device_id, self.token = data["device"], data["device_token"]
        return data

    def get_users(self):
        """GET /devices/{id}/users -> dict keyed by card id (or F<user_id>)."""
        resp = requests.get(f"{self.base}/devices/{self.device_id}/users",
                            headers=self._auth(), timeout=self.timeout)
        _raise_for(resp)
        return resp.json()

    def post_status(self, status="online", metadata=None):
        """POST /devices/{id}/status. 410 means the device was removed."""
        resp = requests.post(f"{self.base}/devices/{self.device_id}/status",
                             headers=self._auth(), timeout=self.timeout,
                             json={"status": status, "metadata": metadata or {}})
        _raise_for(resp)
        return resp.json()


def make_event(event_type, **fields):
    return {"event_id": str(uuid.uuid4()), "type": event_type, "ts": utc_now(), **fields}


def check_faceprints(users):
    """Return a list of problems found in a user list (empty = all good)."""
    problems = []
    for key, u in users.items():
        fp = u.get("faceprints") or {}
        vec = fp.get("adaptive_descriptor_nomask")
        if fp.get("version") != 9:
            problems.append(f"{key}: version {fp.get('version')} != 9")
        if not isinstance(vec, list) or len(vec) != 515:
            problems.append(f"{key}: descriptor length {len(vec) if isinstance(vec, list) else None} != 515")
        elif any(not isinstance(x, int) or abs(x) > 1023 for x in vec):
            problems.append(f"{key}: descriptor value out of +-1023")
        if "user_id" not in u or "active" not in u:
            problems.append(f"{key}: missing user_id/active")
    return problems
