# Task: test the Face Guard device code against the Id Factory dev server

You are running on a PC that can reach `https://itsumw-dev.idfactory.me`. The original PC could not
(TCP timeouts on 80/443), so all code is written but **nothing has been run against the real server yet**.
Your job: run the checks below, report results. Do **not** change product code unless asked; if something
fails, diagnose and report with the exact output.

## Background (read only what you need)
- API spec: `docs/id_factory_API-Itsu-Integration/01-Manual/camera-api.en.md`
  (sections 3 pair, 4 users, 5 faceprints, 6 heartbeat, 8 retries, 13 test env).
- Three routes, no prefix: `POST /installation/pair` (no auth), `GET /devices/{id}/users` and
  `POST /devices/{id}/status` (both `Authorization: Bearer <device_token>`).
- Test QRs: `docs/id_factory_API-Itsu-Integration/03-QR-Codes/EVG-ITSU-NNN.txt` (JSON; `installationId`,
  `serverLink`, plus simulator ids `sn` and `mac`).
- Scripts (in this folder):
  - `check_api.py` — standalone thin client (`client.py`), raw contract check incl. error codes. Default QR 001.
  - `check_device_flow.py` — runs the REAL device modules: `provisioning.client.pair`,
    `db.remote_provider.RemoteUserDataProvider.load_all`, `provisioning.client.post_status`. Default QR 002.
- Tokens are saved locally (`state.json`, `device_state_NNN.json`, git-ignored) so re-runs reuse the pairing.

## Rules / limits — important
- Re-pairing the same QR from the same hardware: max **5 per hour** (then `429` for the hour). So do not
  use `--repair` unless the saved token is broken (401 on users/heartbeat).
- Failed pair attempts: max 10/hour per installation, 30/min per IP.
- **Never use the same QR in both scripts**: they send different serial/MAC → `409 already paired`.
  If a QR is spent, use the next number (`--qr 3`, `--qr 4`, ...; 001–100 exist).
- Do **not** remove terminals in the Dashboard unless explicitly asked (it permanently spends the QR).
- Never paste the `device_token` or Dashboard password into reports or external tools.

## Setup
Requires Python 3.11+ and the `requests` package only. From the repo root:
```bash
git pull                                   # make sure check_device_flow.py exists
python -m venv .venv
.venv/Scripts/python.exe -m pip install requests pytest     # Linux/macOS: .venv/bin/python
curl -sS -m 15 -o /dev/null -w "%{http_code}\n" https://itsumw-dev.idfactory.me/installation/pair
```
The curl must print `405` (GET not allowed = server reachable). `000`/timeout = still blocked; stop and report.

## Step 1 — raw contract check
```bash
.venv/Scripts/python.exe -m id_factory_server_client.check_api --qr 1
```
Expected: `[PASS]` lines for pair, users, heartbeat, resend same event_id, bad event_id reported,
users/status bad token (401), users no auth (401), pair wrong method (405), wrong content-type (415),
unknown installation (404); ends with `N/N checks passed`, exit 0.

## Step 2 — real device code
```bash
.venv/Scripts/python.exe -m id_factory_server_client.check_device_flow --qr 2
```
Expected: `[PASS] pair` (prints device id, mode, door, interval), `[PASS] users` (count, and
`events=['db_sync_ok', ...]`), `[PASS] heartbeat`; ends with `3/3 checks passed`.
Then run it **again** (no `--repair`): it must say `Reusing saved identity` and still pass.

## Step 3 — unit tests
```bash
.venv/Scripts/python.exe -m pytest provisioning/tests -q
```
Expected: all pass (13 at hand-off).

## How to read results
- `users` count 0 / only `__itsu_empty__` filler = server is fine, nobody with an enrolled face is assigned
  to that door. Not a code bug. Report it; the user will assign people in the Dashboard.
- Each user should show `v=9 len=515`. Anything else is a real finding.
- Heartbeat log line `Heartbeat events not stored: rejected=...` = server refused some events; report it.
- Pair errors (spec section 3): 404 wrong server/QR, 409 QR paired to other hardware (use next QR),
  422 field invalid (report the field), 429 rate cap (wait an hour or use next QR), 503 server-side, retry later.
- Users 401/403 or heartbeat 401/403: token invalid → one `--repair` run is OK.
- Heartbeat 410: terminal was removed in the Dashboard → use next QR.

## Report back
For each step: command, PASS/FAIL lines, final count, and full traceback for any crash.
List any difference between server behaviour and the spec (Id Factory asked to be told about those).
