"""FastAPI app: installation pairing, status intake, and the dashboard.

Route map
    GET    /                      dashboard: device list (HTML)
    GET    /new                   dashboard: generate a provisioning QR (HTML)
    GET    /device/{id}           dashboard: device detail (HTML)

    POST   /installation          dashboard: create an installation + unsigned QR
    POST   /installation/pair     device pairs by hardware serial + MAC
    POST   /devices/{id}/status   device heartbeat (Bearer device_token)
    GET    /devices/{id}/users    device: fetch its assigned face users (Bearer device_token)
    POST   /devices/{id}/users    dashboard: replace a device's assigned face users
    GET    /devices               list devices with derived online/offline
    GET    /devices/{id}          device detail + status history
    DELETE /devices/{id}          soft-delete (suspend) a device
    GET    /devices/{id}/events   recent device events, optionally filtered by type
    DELETE /devices/{id}/events   clear a device's stored event log
    GET    /installation          list installations
    GET    /healthz               unauthenticated liveness probe

    GET/POST /customers           customer CRUD (idempotent by name)
    GET/POST /sites?customer_id=  site CRUD (idempotent by name within customer)
    GET/POST /doors?site_id=      door CRUD (idempotent by name within site)

    All dashboard endpoints above are HTTP-Basic-authed via require_admin when
    ADMIN_USER/ADMIN_PASSWORD are set. Device endpoints differ: /installation/pair
    is unauthenticated (it is how a device obtains credentials), and status/users
    use the per-device Bearer device_token.
"""

import hashlib
import json
import os
import secrets
import sqlite3
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from server import auth, config, db, models, pairing, people, terminal, timeutil
from server.installations import install_routes

_HERE = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=os.path.join(_HERE, "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Face Guard Device Dashboard", version="0.1.0", lifespan=lifespan)


# =====================================================
# Helpers
# =====================================================

def _json_loads(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _device_summary(row: sqlite3.Row) -> models.DeviceSummary:
    """Row -> summary, deriving online/offline rather than storing it."""
    age = timeutil.age_seconds(row["last_seen_at"]) if row["last_seen_at"] else None
    return models.DeviceSummary(
        device_id=row["device_id"],
        serial=row["serial"] if "serial" in row.keys() else None,
        name=row["name"],
        customer_id=row["customer_id"],
        site_id=row["site_id"],
        door_id=row["door_id"],
        device_mode=row["device_mode"],
        mac=row["mac"],
        device_type=row["device_type"],
        fw_version=row["fw_version"],
        app_version=row["app_version"],
        ip_address=row["ip_address"],
        registered_at=row["registered_at"],
        last_seen_at=row["last_seen_at"],
        status=row["status"],
        online=age is not None and age <= config.HEARTBEAT_TIMEOUT_SEC,
        last_seen_age_sec=age,
        metadata=_json_loads(row["metadata"]),
        state=row["state"] if "state" in row.keys() else "active",
        suspended_at=row["suspended_at"] if "suspended_at" in row.keys() else None,
    )


# =====================================================
# Auth
# =====================================================

_basic = HTTPBasic(auto_error=False)


def require_admin(credentials: Optional[HTTPBasicCredentials] = Depends(_basic)) -> None:
    """Dashboard-side auth. A no-op unless ADMIN_USER and ADMIN_PASSWORD are set,
    which keeps local development frictionless."""
    if not config.admin_auth_enabled():
        return

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Basic"},
    )
    if credentials is None:
        raise unauthorized

    # compare_digest on both halves so neither is a timing oracle.
    user_ok = secrets.compare_digest(credentials.username, config.ADMIN_USER)
    pass_ok = secrets.compare_digest(credentials.password, config.ADMIN_PASSWORD)
    if not (user_ok and pass_ok):
        raise unauthorized


# =====================================================
# Provisioning
# =====================================================

pairing.register(app)   # before install_routes: /installation/pair must win over /installation/{id}
install_routes(app, require_admin)
terminal.register(app)


@app.post("/devices/{device_id}/users", dependencies=[Depends(require_admin)])
def assign_device_users(
    device_id: str,
    body: Dict[str, Any],
    conn: sqlite3.Connection = Depends(db.get_db),
):
    """Dashboard: replace the people of this device's door (full replacement).

    Anyone missing from the upload becomes a 24 h tombstone (active: false).
    """
    row = conn.execute("SELECT * FROM devices WHERE device_id = ?", (device_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Unknown device")
    try:
        entries = people.parse_upload(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    door = (row["customer_id"], row["site_id"], row["door_id"])
    with conn:
        counts = people.replace_door_users(conn, door, entries)
    return {"ok": True, "device_id": device_id, "user_count": counts["active"], "removed": counts["removed"]}


# =====================================================
# Customer / Site / Door management (dashboard dropdowns)
# =====================================================

def _get_or_create(
    conn: sqlite3.Connection, table: str, name: str, parent_col: Optional[str] = None,
    parent_val: Optional[int] = None,
) -> sqlite3.Row:
    """Insert a named record (idempotently) and return the resulting row.

    If a record with the same name (under the same parent) already exists, it is
    returned rather than erroring -- so the dashboard's "+ add" is safe to click
    twice and re-selecting an existing name just resolves to it.
    """
    now = timeutil.now_ts()
    if parent_col is not None:
        existing = conn.execute(
            f"SELECT * FROM {table} WHERE {parent_col} = ? AND name = ?",
            (parent_val, name),
        ).fetchone()
        if existing is not None:
            return existing
        cur = conn.execute(
            f"INSERT INTO {table} ({parent_col}, name, created_at) VALUES (?, ?, ?)",
            (parent_val, name, now),
        )
    else:
        existing = conn.execute(
            f"SELECT * FROM {table} WHERE name = ?", (name,)
        ).fetchone()
        if existing is not None:
            return existing
        cur = conn.execute(
            f"INSERT INTO {table} (name, created_at) VALUES (?, ?)", (name, now)
        )
    conn.commit()
    return conn.execute(
        f"SELECT * FROM {table} WHERE id = ?", (cur.lastrowid,)
    ).fetchone()

@app.get(
    "/customers",
    response_model=List[models.Customer],
    dependencies=[Depends(require_admin)],
)
def list_customers(conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute("SELECT id, name FROM customers ORDER BY name").fetchall()
    return [models.Customer(id=r["id"], name=r["name"]) for r in rows]

@app.post(
    "/customers",
    response_model=models.Customer,
    dependencies=[Depends(require_admin)],
)
def create_customer(
    body: models.CreateCustomerRequest, conn: sqlite3.Connection = Depends(db.get_db)
):
    row = _get_or_create(conn, "customers", body.name.strip())
    return models.Customer(id=row["id"], name=row["name"])

@app.get(
    "/sites",
    response_model=List[models.Site],
    dependencies=[Depends(require_admin)],
)
def list_sites(customer_id: int, conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute(
        "SELECT id, customer_id, name FROM sites WHERE customer_id = ? ORDER BY name",
        (customer_id,),
    ).fetchall()
    return [
        models.Site(id=r["id"], customer_id=r["customer_id"], name=r["name"])
        for r in rows
    ]

@app.post(
    "/sites",
    response_model=models.Site,
    dependencies=[Depends(require_admin)],
)
def create_site(
    body: models.CreateSiteRequest, conn: sqlite3.Connection = Depends(db.get_db)
):
    if conn.execute(
        "SELECT 1 FROM customers WHERE id = ?", (body.customer_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="Unknown customer")
    row = _get_or_create(
        conn, "sites", body.name.strip(), "customer_id", body.customer_id
    )
    return models.Site(id=row["id"], customer_id=row["customer_id"], name=row["name"])

@app.get(
    "/doors",
    response_model=List[models.Door],
    dependencies=[Depends(require_admin)],
)
def list_doors(site_id: int, conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute(
        "SELECT id, site_id, name FROM doors WHERE site_id = ? ORDER BY name",
        (site_id,),
    ).fetchall()
    return [models.Door(id=r["id"], site_id=r["site_id"], name=r["name"]) for r in rows]

@app.post(
    "/doors",
    response_model=models.Door,
    dependencies=[Depends(require_admin)],
)
def create_door(
    body: models.CreateDoorRequest, conn: sqlite3.Connection = Depends(db.get_db)
):
    if conn.execute(
        "SELECT 1 FROM sites WHERE id = ?", (body.site_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="Unknown site")
    row = _get_or_create(conn, "doors", body.name.strip(), "site_id", body.site_id)
    return models.Door(id=row["id"], site_id=row["site_id"], name=row["name"])

# =====================================================
# Read APIs
# =====================================================

@app.get(
    "/devices",
    response_model=List[models.DeviceSummary],
    dependencies=[Depends(require_admin)],
)
def list_devices(conn: sqlite3.Connection = Depends(db.get_db)):
    # Acknowledged removals stay in the DB (the token must keep answering 410
    # forever) but are hidden from the list.
    rows = conn.execute(
        "SELECT * FROM devices WHERE state != 'revoked_ack' "
        "ORDER BY last_seen_at DESC, registered_at DESC"
    ).fetchall()
    return [_device_summary(row) for row in rows]


@app.delete(
    "/devices/{device_id}",
    response_model=models.DeleteDeviceResponse,
    dependencies=[Depends(require_admin)],
)
def delete_device(device_id: str, conn: sqlite3.Connection = Depends(db.get_db)):
    """Remove a device: suspend it (soft delete).

    The row is kept as a tombstone rather than hard-deleted, so the device's
    next heartbeat can be answered with 410 and it can drop its own identity.
    After the device is told (410) it is hidden from the list, but the row
    stays so every later heartbeat keeps getting 410. Idempotent.
    """
    row = conn.execute(
        "SELECT state FROM devices WHERE device_id = ?", (device_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Unknown device")

    # Only move active -> suspended; leave an already-acknowledged removal alone.
    if row["state"] == "active":
        conn.execute(
            "UPDATE devices SET state = 'suspended', suspended_at = ? WHERE device_id = ?",
            (timeutil.now_ts(), device_id),
        )
        conn.execute("UPDATE installations SET status = 'removed' WHERE device_id = ?", (device_id,))
        conn.commit()
        new_state = "suspended"
    else:
        new_state = row["state"]

    return models.DeleteDeviceResponse(ok=True, device_id=device_id, state=new_state)

@app.get(
    "/devices/{device_id}",
    response_model=models.DeviceDetail,
    dependencies=[Depends(require_admin)],
)
def get_device(device_id: str, conn: sqlite3.Connection = Depends(db.get_db)):
    row = conn.execute(
        "SELECT * FROM devices WHERE device_id = ?", (device_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Unknown device")

    history = conn.execute(
        "SELECT ts, status, metadata FROM status_history WHERE device_id = ? ORDER BY id DESC LIMIT 50",
        (device_id,),
    ).fetchall()

    return models.DeviceDetail(
        **_device_summary(row).model_dump(),
        history=[
            models.StatusHistoryEntry(
                ts=h["ts"], status=h["status"], metadata=_json_loads(h["metadata"])
            )
            for h in history
        ],
    )


@app.get(
    "/devices/{device_id}/events",
    response_model=List[models.DeviceEvent],
    dependencies=[Depends(require_admin)],
)
def list_device_events(
    device_id: str,
    limit: int = 100,
    type: Optional[str] = None,
    conn: sqlite3.Connection = Depends(db.get_db),
):
    """Recent device events, newest first, optionally filtered by type."""
    limit = max(1, min(limit, config.EVENTS_LIMIT))
    if type:
        rows = conn.execute(
            """SELECT ts, received_at, type, data FROM events
                WHERE device_id = ? AND type = ? ORDER BY id DESC LIMIT ?""",
            (device_id, type, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT ts, received_at, type, data FROM events
                WHERE device_id = ? ORDER BY id DESC LIMIT ?""",
            (device_id, limit),
        ).fetchall()
    return [
        models.DeviceEvent(
            ts=r["ts"],
            received_at=r["received_at"],
            type=r["type"],
            data=_json_loads(r["data"]),
        )
        for r in rows
    ]


@app.delete(
    "/devices/{device_id}/events",
    response_model=models.ClearEventsResponse,
    dependencies=[Depends(require_admin)],
)
def clear_device_events(
    device_id: str, conn: sqlite3.Connection = Depends(db.get_db)
):
    """Clear this device's stored event log.

    Removes only the `events` rows for this device -- the device row, its
    status history, and its assigned users are left untouched. Idempotent:
    clearing an already-empty log returns deleted=0. Because ingestion is keyed
    by device-generated event_id, cleared events are not re-created unless the
    device actually resends them on a later heartbeat.
    """
    if conn.execute(
        "SELECT 1 FROM devices WHERE device_id = ?", (device_id,)
    ).fetchone() is None:
        raise HTTPException(status_code=404, detail="Unknown device")

    cur = conn.execute("DELETE FROM events WHERE device_id = ?", (device_id,))
    conn.commit()
    return models.ClearEventsResponse(
        ok=True, device_id=device_id, deleted=cur.rowcount
    )

@app.get("/healthz")
def healthz():
    return {"ok": True, "server_time": timeutil.now_ts()}


# =====================================================
# Dashboard (HTML)
# =====================================================

@app.get("/", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def page_devices(request: Request):
    # The table body is rendered client-side from GET /devices so the initial
    # paint and the 5s refresh share one code path instead of two.
    return templates.TemplateResponse(
        request,
        "devices.html",
        {"heartbeat_timeout": config.HEARTBEAT_TIMEOUT_SEC},
    )


@app.get("/new", response_class=HTMLResponse, dependencies=[Depends(require_admin)])
def page_new_device(request: Request):
    return templates.TemplateResponse(
        request,
        "new.html",
        {"default_validity": config.DEFAULT_VALIDITY_MINUTES},
    )


@app.get(
    "/device/{device_id}",
    response_class=HTMLResponse,
    dependencies=[Depends(require_admin)],
)
def page_device_detail(
    device_id: str, request: Request, conn: sqlite3.Connection = Depends(db.get_db)
):
    detail = get_device(device_id, conn)
    return templates.TemplateResponse(
        request, "device_detail.html", {"device": detail}
    )
