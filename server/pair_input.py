"""Input validation and failure type for POST /installation/pair (camera API section 3)."""

import json
import re

from server import config

MAX_BODY = 2048
FAIL_PER_IP_PER_MIN = 30
FAIL_PER_INSTALLATION_PER_HOUR = 10
REPAIRS_PER_HOUR = 5

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_MAC_RE = re.compile(r"^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
_PI_SERIAL_RE = re.compile(r"^[0-9a-f]{16}$")
_DEV_SERIAL_RE = re.compile(r"^dev-[a-z0-9_-]{1,124}$")


class Fail(Exception):
    """A refused pairing. `count` says whether it feeds the failure rate limit."""

    def __init__(self, status, detail, installation_id=None, count=True):
        super().__init__(detail)
        self.status, self.detail = status, detail
        self.installation_id, self.count = installation_id, count


def parse(raw, content_type):
    """Return (installation_id, MAC upper case, serial lower case) or raise Fail."""
    if len(raw) > MAX_BODY:
        raise Fail(413, "Request too large")
    if content_type != "application/json":
        raise Fail(415, "Unsupported media type")
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise Fail(422, "installationId invalid")
    iid, mac, serial = body.get("installationId"), body.get("mac"), body.get("serial")
    if not (isinstance(iid, str) and _ID_RE.match(iid)):
        raise Fail(422, "installationId invalid")
    if not (isinstance(mac, str) and _MAC_RE.match(mac)):
        raise Fail(422, "mac invalid", iid)
    serial = serial.strip().lower() if isinstance(serial, str) else ""
    pi_ok = bool(_PI_SERIAL_RE.match(serial)) and int(serial, 16) != 0
    dev_ok = config.ALLOW_DEV_SERIAL and bool(_DEV_SERIAL_RE.match(serial))
    if not (pi_ok or dev_ok):
        raise Fail(422, "serial invalid", iid)
    return iid, mac.upper(), serial
