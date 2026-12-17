"""Unsigned installation pairing, alongside the legacy provisioning routes."""

import base64
import io
import json
import re
import secrets
import time
import uuid

import qrcode
from fastapi import Depends, HTTPException
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from server import config, db, models, timeutil


class CreateInstallation(BaseModel):
    customer_id: str = Field(min_length=1, max_length=64)
    site_id: str = Field(min_length=1, max_length=64)
    door_id: str = Field(min_length=1, max_length=64)
    deviceType: str = Field(default="Genie Door Camera Lite", min_length=1, max_length=128)
    # Per-door operating mode (FR-MODE-01). Carried through the QR so an
    # attendance terminal can be paired as time_registry, not just face_only.
    device_mode: models.DeviceMode = models.DEFAULT_DEVICE_MODE
    # Wi-Fi the device must join to reach us; defaults to "local" (LAN cable).
    network_profile: models.NetworkProfile = Field(
        default_factory=models.LocalNetworkProfile
    )
    # Optional hardware binding, as in Id Factory QRs (sn + mac). When set, only
    # that board can pair with this installation.
    sn: Optional[str] = None
    mac: Optional[str] = None

    @field_validator("sn", mode="before")
    @classmethod
    def _check_sn(cls, value):
        if value in (None, ""):
            return None
        value = str(value).strip().lower()
        if re.fullmatch(r"[0-9a-f]{16}", value) and int(value, 16):
            return value
        if config.ALLOW_DEV_SERIAL and re.fullmatch(r"dev-[a-z0-9_-]{1,124}", value):
            return value
        raise ValueError("sn must be a 16-digit hex Pi serial")

    @field_validator("mac", mode="before")
    @classmethod
    def _check_mac(cls, value):
        if value in (None, ""):
            return None
        raw = re.sub(r"[^0-9A-Fa-f]", "", str(value))
        if len(raw) != 12:
            raise ValueError("mac must be 12 hex digits")
        return ":".join(raw[i:i + 2] for i in range(0, 12, 2)).upper()


# Fixed example values copied from the Id Factory sample QRs (their inventory ids).
_SAMPLE_SC, _SAMPLE_INS, _SAMPLE_MODEL = 223, 122, "F455"


def build_payload(installation_id, body, profile):
    """QR content shaped like an Id Factory v2 QR (extra keys are ignored by devices)."""
    now = int(time.time())
    link = config.PUBLIC_BASE_URL
    payload = {
        "installationId": installation_id, "deviceType": body.deviceType, "serverLink": link,
        "fmt": "itsu-qr", "v": 2, "jti": str(uuid.uuid4()), "iat": now, "nbf": now,
        "mw": str(uuid.uuid5(uuid.NAMESPACE_URL, link)), "mwurl": link,
        "mwkind": "PUBLIC" if link.startswith("https://") else "LOCAL",
        "sc": _SAMPLE_SC, "ins": _SAMPLE_INS,
    }
    if body.sn:
        payload["sn"] = body.sn
    if body.mac:
        payload["mac"] = body.mac.replace(":", "")
    payload.update({
        "mdl": _SAMPLE_MODEL,
        "detail": f"{body.customer_id} / {body.site_id} / {body.door_id}",
        "net": {"t": "wifi" if profile.get("mode") == "wifi" else "eth", "ip": "dhcp"},
        "sig": None,
    })
    return payload


def summary(row):
    return {
        "_id": row["installation_id"], "deviceType": row["device_type"],
        "customer": {"_id": row["customer_id"], "name": row["customer_id"],
                     "serverType": "remote", "serverLink": config.PUBLIC_BASE_URL},
        "venue": row["site_id"],
        "gate": {"_id": row["door_id"], "name": row["door_id"], "status": True},
        "status": row["status"], "device": row["device_id"],
        "device_mode": row["device_mode"] or models.DEFAULT_DEVICE_MODE,
        "network_profile": json.loads(row["network_profile"] or '{"mode":"local"}'),
        "timeStamp": row["paired_at"] or row["created_at"],
    }


def install_routes(app, require_admin):
    @app.post("/installation", status_code=201, dependencies=[Depends(require_admin)])
    def create_installation(body: CreateInstallation, conn=Depends(db.get_db)):
        installation_id = secrets.token_hex(12)
        now = timeutil.now_ts()
        profile = body.network_profile.model_dump()
        with conn:
            conn.execute(
                """INSERT INTO installations
                (installation_id, customer_id, site_id, door_id, device_type, device_mode, network_profile,
                 created_at, hw_serial, hw_mac)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (installation_id, body.customer_id, body.site_id, body.door_id,
                 body.deviceType, body.device_mode, json.dumps(profile), now, body.sn, body.mac),
            )
        payload = build_payload(installation_id, body, profile)
        # Only carry the Wi-Fi block when there is one: a "local" profile is the
        # device-side default, and omitting it keeps the QR smaller to scan.
        if profile.get("mode") == "wifi":
            payload["networkProfile"] = profile
        output = io.BytesIO()
        qrcode.make(json.dumps(payload, separators=(",", ":"))).save(output, format="PNG")
        return {"_id": installation_id, "status": "pending", "payload": payload,
                "qr_png": "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")}

    @app.get("/installation", dependencies=[Depends(require_admin)])
    def list_installations(conn=Depends(db.get_db)):
        return [summary(row) for row in conn.execute("SELECT * FROM installations ORDER BY created_at DESC")]

    @app.get("/installation/{installation_id}", dependencies=[Depends(require_admin)])
    def get_installation(installation_id: str, conn=Depends(db.get_db)):
        row = conn.execute("SELECT * FROM installations WHERE installation_id=?", (installation_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Installation not found")
        return summary(row)
