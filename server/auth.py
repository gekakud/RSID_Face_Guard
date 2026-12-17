"""Device-side auth shared by the terminal routes (Bearer device_token)."""

import hashlib
import sqlite3
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from server import db

_bearer = HTTPBearer(auto_error=False)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_ip(request: Request) -> Optional[str]:
    # Render (and any reverse proxy) puts the real client first in X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def device_auth(
    device_id: str,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    conn: sqlite3.Connection = Depends(db.get_db),
) -> sqlite3.Row:
    """Resolve the bearer token to a device and check it is the one in the path.

    A removed device keeps its row (and token) so the heartbeat can keep
    answering 410; callers check `row["state"]`.
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token",
                            headers={"WWW-Authenticate": "Bearer"})
    row = conn.execute(
        "SELECT * FROM devices WHERE token_hash = ?", (hash_token(credentials.credentials),)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid device token",
                            headers={"WWW-Authenticate": "Bearer"})
    if row["device_id"] != device_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Token does not belong to this device")
    return row
