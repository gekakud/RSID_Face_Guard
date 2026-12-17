# **Itsu Middleware camera API** 

Integration guide for the manufacturer · Itsu Middleware 1.5.4 

Id Factory December 2026 

Itsu Middleware 1.5.4. Contract between the door terminal (RSID Face Guard firmware) and the Itsu Middleware: QR pairing, user list download and heartbeat with events. This is the COMPLETE contract: there are no other routes a terminal calls. 

Spanish version of this document: `camera-api.es.pdf` , in the same folder of this package (in the repository, `docs/camera-api.md` ). They are two files instead of one bilingual document because the audience of each language is different (the manufacturer works in English, the Id Factory team in Spanish) and interleaved text doubles the reading cost. **Both files are kept in parallel: every change goes into both.** 

Formal contract in OpenAPI 3.0: `https://itsumw-dash-dev.idfactory.me/ItsuMiddleware/swagger/camera/swagger.json` , the document published by the test environment itself (section 12). The application produces it on every version and a test fails when it drifts, so it is the exact reference for schemas, status codes and examples. It is read live on purpose: a copy stored next to this guide goes stale as soon as the contract changes, and the contract is going to change. This guide explains the flow; the OpenAPI document defines the shape. 

## **1. Overview** 

|**#**|**Route**|**Called by**|**Auth**|**How often**|
|---|---|---|---|---|
|1|`POST`|the|none: the `installationId`of the QR is|once per QR scan|
||`/installation/pair`|terminal|the credential||
|2|`GET`|the|`Authorization: Bearer`|at start-up, once after pairing, then|
||`/devices/{id}/users`|terminal|`<device_token>`|every 60 s|
|3|`POST`|the|`Authorization: Bearer`|every `heartbeat_interval_sec`|
||`/devices/{id}/status`|terminal|`<device_token>`||

All three live at the ROOT of the host, with no prefix. The base URL is the `serverLink` of the QR. 

Conventions for the whole channel: 

- Timestamps are UTC, exactly `YYYY-MM-DDTHH:MM:SSZ` , with no offset and no fractional seconds. 

- On these three routes every error body is `{"detail":"..."}` with `application/json` , including the ones produced by routing (404, 405) and by the size limit (413). The `detail` text is written for the technician standing in front of the terminal. A 404 whose body is `{"code":"NOT_FOUND"}` does NOT come from the camera channel: it means that route does not exist on the host you called, almost always because the Dashboard host was used instead of the camera host (section 14.4). 

- Every response carries `Cache-Control: no-store` . 

- There are no redirects: the Middleware nginx never redirects http to https, because the terminal does not follow redirects when pairing. 

- The terminal decides access on its own, from the list it downloaded. A failed call never opens or closes a door. 

- **There is no log channel.** The contract has no route and no field for sending terminal logs to the Middleware. The only thing travelling to the server is the business events of the heartbeat (section 6). Terminal logs stay on the terminal. 

### **The four things that cause the most confusion** 

These generate most of the questions during an integration. Each one is explained where it belongs; they are gathered here to keep them in mind. 

1. **If the person is not assigned to THE DOOR of that camera, their list arrives empty** (with the `__itsu_empty__` filler) and it looks like a failure when the system worked fine. Being on the door and `active` is the permission: there are no schedules and no rules on the terminal (section 4). 

2. **The** **`device_token` is handed over once** , in the pair response. There is no route to ask for it again. If it is lost, the only way out is to pair again, which issues a new token and voids the previous one (section 3). 

3. **Re-pairing from the same terminal requires the EXACT** **`serial` and** **`mac` .** Any difference is read as different hardware and answers `409` , not `200` (section 3). 

4. **A faceprint is 515 integers, not 512** , and `version` is always `9` . The last three are the service tail `[2, 0, 0]` . A different length or version makes the comparison fail (section 5). 

## **2. The installation QR** 

**You do not generate QRs.** Id Factory hands you the cameras already registered in the inventory and their QRs already issued, with no expiry: you take one, show it to your camera and carry on from there. You do not have to open the activation wizard, pick which Middleware the installation points at, or manage inventory. This section is here because your firmware has to **read and validate** the QR content, not because you have to produce it. 

Fields the terminal needs and validates ( `qr_scanner/payload.py` ): 

|**Field**|**Required**|**Content**|
|---|---|---|
|`installation`|yes|Installation id, `^[A-Za-z0-9_-]{1,128}$`(24 hex characters in practice). It is the pairing|
|`Id`||credential.|
|`deviceType`|yes|Terminal model, for example `Genie Door Camera Lite`.|
|`serverLink`|yes|Middleware base URL. No user, no password, no query, no fragment. It must be the FINAL URL (redirects are not followed).|
|`networkProfile`|no|Only `{"mode":"local"}`or `{"mode":"wifi","wifi":`|
|`le`||`{"ssid":"...","password":"..."}}` . Absent means local.|

The Middleware QR v2 also carries fields of its own installation bookkeeping ( `fmt` , `v` , `jti` , `iat` , `nbf` , `mw` , `mwurl` , `mwkind` , `sc` , `ins` , `mdl` , `sig` ). The terminal ignores them, which is the right behaviour: **the three mandatory names are in exact camelCase and the terminal must not reject a QR for carrying keys it does not know.** 

On a good scan the terminal queues `qr_accepted` , joins the Wi-Fi network when the QR carries one, and only then calls `pair` . On a bad scan it queues `qr_rejected` and calls nothing. 

## **3. Pairing:** **`POST /installation/pair`** 

No `Authorization` header. `Content-Type: application/json` is mandatory (otherwise 415). Body of at most 2048 bytes (otherwise 413). 

```
{
  "installationId": "16e467fae6e2692c8255c33a",
  "mac": "AA:BB:CC:DD:EE:FF",
  "serial": "10000000abcd1234"
}
```

`mac` : `^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$` . The terminal sends it in upper case. 

- `serial` : Raspberry Pi board serial, 16 hex digits, not all zeros. It is the HARDWARE KEY: the same board 

- keeps its `device` id across pairings. Development machines may send `dev-<name>` , which a hosted instance always rejects. 

### **What the server does, in one transaction** 

1. The installation must exist and belong to a customer whose service is active. 

2. A `PENDING` installation is a first pairing: a new `device_token` is issued and, if that board was already paired to another installation, the older one is marked as replaced. 

3. A `PAIRED` installation accepts a repeat call only from the SAME hardware (same `serial` , same `mac` ), at most 5 times per hour. Each accepted repeat issues a NEW token and the previous one stops working. 

4. `REPLACED` and `REMOVED` are final: another QR is needed (use another of the ones you received). 

Moving a terminal to another door is another installation and another QR, not an error. When the call fails, nothing is stored on the terminal. 

Failed attempts are rate limited: 30 per minute per source IP and 10 per hour per installation. 

### **Response 200** 

- `{ "_id": "16e467fae6e2692c8255c33a", "status": "paired", "deviceType": "Genie Door Camera Lite", "customer": { "_id": "acme", "name": "Acme", "serverType": "local", "serverLink": "https://192.168.0.1:8443" },` 

- `"venue": "sede-norte", "gate": { "_id": "puerta-1", "name": "Puerta 1", "status":` **`true`** `}, "device": "3f9a2c7e5b184d6fa91c7e2b", "device_mode": "card_and_face", "network_profile": { "mode": "local" },` 

- `"timeStamp": "2026-12-15T15:02:00Z",` 

- `"device_token": "EXAMPLE_device_token_do_not_use_00000000000",` 

- `"heartbeat_interval_sec": 30` 

```
}
```

|**Field**|**What to do with it**|
|---|---|
|`_id`|Must equal the `installationId`that was sent. If it differs, the response is invalid: store nothing.|
|`status`|Must be `paired`.|
|`device`|Terminal id, 24 lower-case hex characters. It goes in the URL of routes 2 and 3.|

|**Field**|**What to do with it**|
|---|---|
|`device_token`|Bearer token of the terminal, 43 base64url characters. It is the camera credential: see section 10.|
|`device_mode`|`card_only`, `card_and_face`, `face_only`or `time_registry`. Applied at boot.|
|`heartbeat_interval_sec`|Seconds between heartbeats, between 5 and 300. On the Middleware the customer sets it (30 s by default).|
|`customer._id`, `venue`,|Stored as `customer_id`, `site_id`, `door_id`.|
|`gate._id`||
|`network_profile`|`{"mode":"local"}`or `{"mode":"wifi"}`. It NEVER carries the ssid or the password: those travel only in the QR. It may be omitted.|

### **Pairing errors** 

|**Code**|**`detail`**|**Cause and what to do**|
|---|---|---|
|404|`Installation not found; generate a QR on this server`|The installation does not exist on THAT server. Use one of the QRs Id Factory delivered for that server (the `serverLink`of the QR and the server you call must be the same).|
|409|`Installation is no longer active; generate a new QR`|Installation replaced or removed, or without site or door. Use another of the QRs you received.|
|409|`Installation is already paired; generate a new QR`|It is paired to OTHER hardware (different `serial`or `mac`). Use another of the QRs you received.|
|409|`Hardware is registered to another customer; contact the administrator`|That board serial belongs to another customer. The administrator resolves it.|
|409|`Server is not active for this customer; contact the administrator`|The customer service is suspended or revoked.|
|413|`Request too large`|Body over 2048 bytes.|
|415|`Unsupported media type`|`Content-Type`other than `application/json`.|
|422|`installationId invalid`, `mac invalid` , `serial invalid`|A field fails validation. `detail`names the field.|
|429|`Too many attempts; wait and scan again`|Failure rate limit, or more than 5 re-pairings within an hour. Wait and scan again.|
|405|`Method not allowed`|Method other than POST on that path.|
|500|`Internal error; scan again`|Unexpected error. Nothing was stored.|
|503|`Service temporarily unavailable; try again`|The server cannot pair right now (customer key unavailable, locked server, key rotation in progress, or the transaction timed out). The installation state did not change.|

No pairing code is retried automatically: the technician fixes the cause and scans again. 

## **4. User list:** **`GET /devices/{id}/users`** 

With `Authorization: Bearer <device_token>` . At start-up, once right after pairing, then every 60 s. 

The response is a JSON object with one entry per person allowed through THIS terminal's door. The key is the card id as the reader reads it. 

```
{
  "2325780402": {
    "user_id": 1,
    "name": "Emma Stone",
    "active": true,
    "permission_level": "User",
    "faceprints": {
      "version": 9,
      "features_type": 0,
      "flags": 3,
      "adaptive_descriptor_nomask": [-142, 87, -310, 455, 12, 2, 0, 0]
    }
  }
}
```

The array is shortened in the example: a real one carries exactly 515 integers (section 5). 

Rules the Middleware honours: 

- **The list is a full replacement set.** Whatever a usable 200 returns is exactly what the door honours from then on. Because of that the server NEVER returns a partial list: when it cannot build the complete list it answers 503 and the terminal keeps the list it had. 

- **It never returns** **`{}` .** When the door has nobody left, the server sends a single inactive filler record with key `__itsu_empty__` , `user_id -1` and 515 zeros. Store it like any other inactive user: it can never open a door and it is skipped in the 1:N search. That filler is what makes the revocation of the last user effective, because a truly empty list would change nothing on the terminal. 

- **`face_only` mode:** there is no card reader, so the key is the synthetic `F<user_id>` (for example `F1` ). In 

- the card modes, a person with no card id is left out of the list. 

- **Tombstones:** a person removed from the door stays in the list for 24 hours with `active: false` , so the terminal learns about the revocation even if it missed a sync. After that window the record disappears. 

- **Only this door.** Being present and `active` is the permission: the terminal has no schedules and no perdoor rules. 

- `permission_level` is informational and on this server it is always `User` . 

#### Status codes: 

|**Code**|**`detail`**|**What to do**|
|---|---|---|
|401|`Missing bearer token`,|Header missing or token unknown (for example after the terminal record was deleted).|
||`Invalid device token`|Failed sync: keep the list and retry.|
|403|`Token does not belong`|The token belongs to another terminal. Same as above.|
||`to this device`||
|403|`Device removed`, `Binding`|The terminal was removed or the customer service is revoked.**Nothing is wiped**|
||`revoked`|**because of this:**the wipe is ordered only by the 410 of the heartbeat.|
|405|`Method not allowed`|Method other than GET.|

|**Code**|**`detail`**|**What to do**|
|---|---|---|
|500|`Internal error; scan`|Unexpected error. Keep the list.|
||`again`||
|503|`Service temporarily`|The complete list could not be built (customer key unavailable, door above 1000 users, or|
||`unavailable; try again`|a failed read). Never a partial list. Keep the list and retry at the next sync.|

**410 is never answered here.** A removed terminal can still fetch its list until its next heartbeat, which is where it is told. 

## **5. Faceprint format** 

The Middleware delivers the template in the exact shape the firmware expects (RealSense ID SDK 1.3.1). Pass the object through unchanged: do not round, reorder or convert. 

|**Key**|**Value**|
|---|---|
|`version`|Always `9`( `RSID_FACEPRINTS_VERSION`). A different version makes the comparison fail.|
|`features_type`|`0`= W10 (live infrared capture, what is used today), `1`= RGB (template taken from a photograph). The customer sets it on the Middleware, `0`by default.|
|`flags`|`3`in practice (enrolment without mask).|
|`adaptive_descriptor`|Exactly `515`integers: 512 features plus the service tail `[2, 0, 0]`(index 512 is|
|`or_nomask`|`VecFlagValidWithoutMask`, 513 is the norm, 514 is spare). Every value within +-1023.|

The Middleware validates version, `features_type` , length and range of EVERY record before serving it, and drops the person (does not send them) when their vector cannot be adapted. That is why a list that is served is always well formed. It is serialized as a JSON object with the key `adaptive_descriptor_nomask` ; `adaptive_descriptor_withmask` and `enroll_descriptor` are never sent. 

## **6. Heartbeat and state:** **`POST /devices/{id}/status`** 

With `Authorization: Bearer <device_token>` , every `heartbeat_interval_sec` (never faster than 5 s). 

```
{
  "status": "online",
  "metadata": {
    "app_version": "face-guard",
    "device_type": "F455",
    "serial_port": "/dev/ttyACM0",
    "user_count": 42,
    "camera_available": true,
    "relay_available": true,
    "session_active": false,
    "init_mode_active": false,
    "auth_in_progress": false,
    "storage": { "path": "/", "total_mb": 29820.0, "used_mb": 17540.0, "free_mb": 12280.0,
        "free_pct": 41.2, "low": false },
    "events": [
      { "event_id": "b2c4e6f8-1a3c-4d5e-8f90-2b4d6e8a0c1f", "type": "access_granted", "ts":
        "2026-12-15T15:04:11Z", "user_id": 1, "method": "card" }
    ]
  }
}
```

Response: `{ "ok": true, "server_time": "2026-12-15T15:04:12Z" }` . That is the answer of a healthy heartbeat. If some event could not be stored, the same `200` also carries `rejected_count` , `rejected_events` and `dropped_count` (see "Events"). 

- `status` : `online` while running, `shutting_down` on the final flush. Over 20 characters or absent is stored 

- as `unknown` . 

- `metadata` is an open object. The Middleware keeps only the keys listed above (scalars cut at 256 

- characters, up to 32 keys and 4 KiB in total) and drops the rest without an error. It never stores anything that looks like a secret. **It is not a log channel:** any key outside that list is dropped, so sending traces or log lines through it stores them nowhere. 

- `user_count` confirms a revocation: when it matches the total the server expects, the pending revocation 

- warning closes by itself. 

### **Events** 

- **Stored before the answer.** A `200` means every WELL-FORMED event of the call is persisted and the terminal may delete them. Any other answer keeps them buffered and the terminal resends them. 

- Repeated `event_id` s are ignored ( `INSERT IGNORE` on `(device_id, event_id)` ), so resending after a lost response is safe. 

- The body is read with tolerance, because a non-2xx makes the terminal retry the whole batch: an unknown `status` , a missing `metadata` or an unknown key is dropped and the answer is still `200` . 

- **Watch out for this one: an event the server cannot read is NOT stored, and the answer says so.** Three cases, each with its reason: `EVENT_ID_INVALID` ( `event_id` missing, not a string, or not a UUID), `TYPE_INVALID` ( `type` missing, not a string, empty or over 64 characters) and `NOT_AN_OBJECT` (an array 

- entry that is not a JSON object). The answer is still `200` with `ok:true` , but it carries `rejected_count` with how many were rejected and `rejected_events` with up to 20 of them ( `index` = position inside `metadata.events` counted from 0, `event_id` as it arrived cut at 64 characters, and `reason` ). **Read that** 

- **field: those events were lost, and resending them without fixing the format loses them again.** If you generate the `event_id` s in the firmware, validate the format before sending them. 

- Limits per call: 500 events and 2 MiB of body (413 above that). A body over 512 KiB is cut at that size. Well-formed events that did not fit are counted in `dropped_count` of the answer: send fewer events per call. 

- The three reporting properties are left out when there is nothing to report, so a heartbeat with no rejections answers exactly `{"ok":true,"server_time":"..."}` , just as before version 1.5.4. A firmware that ignores them keeps working, but loses events without noticing. 

- On the server side the rejection leaves a trail: an `EVENTS_REJECTED` security event with the device, the count and the reasons, plus a warning in the server logs with the offending `event_id` s. The same holds for `EVENTS_DROPPED` when something did not fit in the limits. Neither of them is shown on a Dashboard screen: they stay in the records for the administrator to diagnose. 

- While the customer service is suspended or revoked the answer is `200` but the events are NOT processed, so a suspension never makes the terminal buffer grow. 

Every event is stored exactly as it arrives. For access events ( `access_granted` , `access_denied` , `attendance_event` , `auth_matched` , `relay_opened` , `card_unregistered` ) the server also links the person by `user_id` , the `method` (up to 32 characters) and the `reason` (up to 64). A `user_id` of another customer is left unlinked, but the event is stored anyway. Unknown types are accepted. 

The Middleware keeps the last 200 heartbeats per terminal and the events for 400 days. Its logs never contain the body, the token or the full MAC. 

### **Heartbeat status codes** 

|**Code**|**`detail`**|**What to do**|
|---|---|---|
|400|`Invalid JSON`|The body is not a JSON object. Nothing was stored.|
|401|`Missing bearer token`, `Invalid device token`|Failed beat: keep the events, double the delay up to 300 s and keep running from the cached list.**It does not mean the terminal was removed.**|
|403|`Token does not belong to this device`|Same as the 401.|
|405|`Method not allowed`|Method other than POST.|
|410|`Device removed`|**The terminal was removed.**See section 7.|
|413|`Request too large`|Body over 2 MiB: send fewer events per call.|
|500|`Internal error; scan again`|Unexpected error. Keep the events.|
|503|`Service temporarily unavailable; try again`|The events could not be stored (database unavailable or a deadlock that did not clear). Keep the events and retry.|

## **7. Removing a terminal** 

The terminal never asks to be removed. The server tells it by answering **410** to a heartbeat, and that is the only code that orders the wipe. 

- The Middleware answers 410 from the moment the administrator removes the terminal, and keeps answering it afterwards, including while the customer service is suspended or revoked. 

- On a 410 the terminal queues `device_revoked` , tries one last heartbeat, deletes its identity, **erases every user and faceprint** and returns to init mode waiting for a QR. 

- That last heartbeat is not stored: it carries the old token and gets another 410. The proof of the wipe is the server state ( `REMOVED_NOT_TOLD` becomes `REMOVED_TOLD` with the first delivered 410). 

- There is no un-remove. A new QR on the same hardware brings the terminal back, with the SAME `device` id while its record exists. 

- To disable a PERSON the terminal is not removed: the person is sent with `active: false` . 

## **8. Retries, timings and tolerance to outages** 

|**Situation**|**Expected terminal behaviour**|
|---|---|
|Pairing with any error|No retry. It shows the `detail`to the technician, who fixes it and scans again.|
|Pairing with no answer or a timeout|It reports "pairing server unreachable". No retry either.|
|User sync with non-200, network error or non-JSON body|Keeps the list, queues `db_sync_failed`and retries on the next round.|
|User sync 200 with no usable record|Keeps the list and queues `db_sync_ok`with `users`= 0.|
|Heartbeat below 400|Success: deletes the events it sent.|
|Heartbeat 410|Wipe (section 7).|
|Heartbeat with any other code or a network error|Failed beat: keeps the events, doubles the delay from the interval up to 300 s, and the door keeps working from the cache.|

Terminal timeout per call: 10 s. The server answers each route in under 3 s with 100 users on the door; a users response slower than 5 s or heavier than 3 MiB raises an alert for the administrator, not an error for the terminal. 

If the Middleware goes down, doors keep working from the terminal cached list: that is by design and must not change. 

## **9. Where the Middleware and the firmware agree, and where they do not** 

Compared against `DEVICE_SERVER_API.md` of branch `new_qr_code_test` (the manufacturer's own contract) and against the firmware code. 

### **They agree** 

- The three routes, their methods, the prefix-less root, the Bearer on routes 2 and 3, and the frequencies (60 s for users, heartbeat from the pair response). 

- The pair body ( `installationId` , `mac` , `serial` ) and the response fields, including `_id` , `status` , `device` , `device_token` , `device_mode` , `network_profile` and `heartbeat_interval_sec` . 

- The faceprint shape: version 9, `features_type` , `flags` , 515 integers with the `[2, 0, 0]` tail and the +-1023 range. 

- The `{"detail":"..."}` error format and the timestamp format. 

- The list semantics: full replacement, `active: false` to revoke a person, 410 only on the heartbeat, events idempotent by `event_id` and well-formed events stored before answering 200. 

- The reference server limits (500 events, 200 heartbeats) match the Middleware ones, and the 200-event terminal buffer fits comfortably within the 2 MiB per call. 

### **They differ (and why it is not a problem)** 

|**Point**|**Firmware / manufacturer contract**|**Middleware**|**Effect**|
|---|---|---|---|
|409 text for different hardware|`Installation is already paired or device was removed; generate a new QR`|`Installation is already paired; generate a new QR` plus three more texts depending on the cause|Only the text the technician sees changes.**Do not key any** **logic off the** **`detail` text:** **use the status code.**|
|Shape of the 422|On the reference server `detail`can be a list (pydantic errors)|`detail`is ALWAYS a plain string|The terminal already shows the value as it is; with the Middleware it is always readable.|
|Empty list|The reference server may return `{}` and the terminal changes nothing|The Middleware never returns `{}`: it sends the inactive `__itsu_empty__`filler|With the Middleware the last user can actually be revoked. It requires accepting a record with `user_id -1`.|
|Removed terminal asking for users|The reference server only checks the token and serves the list|The Middleware answers 403 `Device removed`|Stricter. The terminal treats it as a failed sync and wipes nothing, which is correct.|
|429 on pairing|Not in the contract|The Middleware uses it for the attempt and re-pairing limits|The terminal already shows the `detail`and does not retry: correct behaviour with no change.|
|415 on pairing|Not documented|The Middleware requires `application/json`|The firmware posts JSON with `requests`, so in practice it is never hit.|
|`permission_ level`|The example shows `employee`|Always `User`|Informational.|

|**Point**|**Firmware / manufacturer contract**|**Middleware**|**Effect**|
|---|---|---|---|
|`network_profile`|Always present in the example|May be omitted, depending on the customer configuration|The terminal keeps its local mode: expected behaviour.|
|QR `networkProf ile`with|The terminal rejects the WHOLE QR when `mode`is not `wifi`or `local`|The Middleware does not emit other modes|Open request: see section 11.|
|Ethernet or proxy||||
|Faceprint validation|The terminal does not check length, range or version at sync; the SDK rejects later, when the face is presented|The Middleware checks all three before serving|The server covers that gap.|

## **10. Security: concrete requests to the manufacturer** 

These three points come from the Id Factory security review of the firmware and the Middleware (SEC-001, SEC-002 and SEC-005 of our internal backlog). We state them openly because they affect the joint product and we want to solve them with you. 

### **10.1 The device token is the camera credential (SEC-001)** 

Today the `device_token` handed out by pairing is stored on the terminal in `device_identity.json` with mode 0600, unencrypted and without a secure element. Anyone with physical access to the SD card or root on the terminal can extract it and impersonate that camera: download the template list of its door and every future enrolment, and send fake heartbeats and events that pollute the reports. It does not allow opening doors (the decision is local) nor seeing other cameras or customers. 

On the Middleware side we already do our part: we store only the SHA-256 of the token, compare it in constant time, rotate the token on every pairing (invalidating the previous one), and removing the camera or revoking the customer invalidates it immediately (410 or 403). 

What we ask for: 

1. Encrypt `device_identity.json` at rest, or keep the token in a secure element or the platform key store. 

2. Bind the token to the module hardware, so that a copy of the SD card in another board is useless. 

3. If you can, support periodic token rotation without a technician on site; the Middleware already issues a new token on every pairing, so the server-side mechanism exists. 

### **10.2 Unencrypted templates on the terminal and http** **`serverLink` (SEC-002)** 

`db/local_provider.py` writes `user_database.json` with no encryption and no permission restriction, and `qr_scanner/payload.py` accepts `http://` in `serverLink` . An http `serverLink` would send the token and the faceprints in the clear over the network; and with access to the SD card the templates are already available without needing the token. Faceprints are biometric data and sensitive data in several jurisdictions. 

What we ask for: 

1. Encrypt `user_database.json` at rest and keep it with minimal permissions, at least as is already done for `device_identity.json` . 

2. Require `https` in `serverLink` , or at least reject `http` outside an explicit laboratory mode. 

3. Erase the templates from disk when the terminal receives the 410 (they are already removed from the live database; it is worth making sure no copies or backups remain on the file system). 

### **10.3 Recognition threshold 400 against the 768 of the SDK (SEC-005)** 

`config.py` defines `CUSTOM_THRESHOLD = 400` and the application grants access on `match_result.success` **or** `score >= 400` , on a 0 to 4096 scale. The strong SDK threshold is 768. A lower threshold raises the false acceptance rate at the doors, and in 1:N ( `face_only` ) it picks the best score above 400, which makes the effect more visible. 

What we ask for: 

1. Confirm whether 400 is a product decision or a test value that stayed in. 

2. If it is a product decision, document the rationale (samples, measured false acceptance rate) so we can pass it on to the customer. 

3. Ideally, make it configurable per installation, with 768 as the default. 

## **11. Open questions for you** 

1. **Firmware version and network model of the ITSU F450 module.** SDK 1.3.1 declares compatibility with F450 major 8; our reference package mentions 9.16.1.1 with `model12` . We need the real value to know whether the vectors we generate are comparable. 

2. **`features_type` of a vector extracted from a photograph.** The SDK tells W10 ( `0` ) from RGB ( `1` ) and uses a separate threshold for RGB. Today the contract says `0 in practice` . If a vector extracted from a photo must be marked `1` , we change the value per customer on the Middleware. 

3. **Model compatibility (our open point P-14).** The faceprint container is closed and verified; what is not proven is that a vector extracted by our engine from a photograph is comparable with the one produced by the module network. It is settled either by a written answer from you or by a test on physical hardware. 

4. **QR network profile.** Today the terminal rejects the whole QR when `networkProfile.mode` is not `wifi` or `local` . Several installations need Ethernet with a static IP or a proxy. We ask for additional modes to be accepted, or at least for an unknown `mode` not to invalidate the entire QR. 

5. **Event types.** If you add new types, the list helps us: the Middleware accepts any type, but the dashboard reports only classify the known ones. 

**12. OpenAPI documentation: where to open it** 

The document is always read live, on the test environment. No copy ships inside the package, on purpose: the contract will keep changing and a local copy would go stale without anyone noticing. 

- **In the browser:** `https://itsumw-dash-dev.idfactory.me/ItsuMiddleware/swagger` , with the selector at the top right set to `ItsuMiddleware Camera API` (section 13). 

- **In your OpenAPI viewer** (Swagger Editor, Redoc, Postman, Insomnia, your IDE viewer): load the document URL, `https://itsumw-dash-dev.idfactory.me/ItsuMiddleware/swagger/camera/swagger.json`

`dev.idfactory.me/ItsuMiddleware/swagger/camera/swagger.json` . All of them take a URL as well as a file. If you need to work offline, save it yourself with `curl -o camera-openapi.json https://itsumwdash-dev.idfactory.me/ItsuMiddleware/swagger/camera/swagger.json` , bearing in mind that the copy is a snapshot of the day you downloaded it. 

The UI is read-only: it does not relax authentication or CORS, and every route still requires its own credential. On a hosted deployment the documentation is published only on the Dashboard host and the camera host answers 404 on that whole path; that is a security decision, and it is why the "Try it out" button may be blocked by CORS (section 14.8). 

## **13. Test environment** 

For integration tests there is the Id Factory **test** environment (DEV; not production, not to be used with installed terminals). It is two hosts, on purpose (section 12): 

|**What it is for**|**URL**|
|---|---|
|The three contract routes (the `serverLink`of|`https://itsumw-dev.idfactory.me`|
|the DEV QRs)||
|Swagger UI|`https://itsumw-dash-dev.idfactory.me/ItsuMiddleware/swagger`|
|Camera OpenAPI document|`https://itsumw-dash-`|
||`dev.idfactory.me/ItsuMiddleware/swagger/camera/swagger.json`|

The camera host does not publish Swagger and the Dashboard host does not serve the camera routes: both answer 404 on purpose, and section 14.4 has a command to check each one. 

**What Id Factory delivers to you** for that environment, so that you do not have to create anything: 

|**What**|**Detail**|
|---|---|
|Registered|100 terminals in the test customer inventory, assigned to you|
|cameras||
|Installation QRs|100 QRs issued**with no expiry**, one per terminal, in the `03-QR-Codes`folder of this package. Use as many|
||as you need|
|Test people|registered and assigned to the doors of those terminals|

If the `03-QR-Codes` folder reaches you empty, or you need more QRs than it carries, ask your Id Factory contact, the person who sent you this document: the QRs are issued on our side and the package may have left before they did. 

Every QR carries the `installationId` and the `serverLink` inside it, so there is nothing to configure: your camera reads the QR and pairs. 

**Testing does not spend a QR.** The same installation accepts repeating the pairing from the SAME hardware (same `serial` and same `mac` ) up to 5 times per hour, and every repetition hands out a new `device_token` that voids the previous one (section 3). You can pair your camera as many times as you need with the same QR. Two things do spend one: going past 5 repetitions within an hour, which answers `429` until that hour is over (that is the cap doing its job, not a failure), and removing the terminal, which leaves the installation in `REMOVED` for good. In those two cases take the next QR. 

To test against that environment without depending on your hardware, the package carries a **camera simulator** that walks the same cycle and shows the curl and the response of every call: section 15. 

### **Your Middleware Dashboard user** 

To integrate the three routes you need no account at all: pairing uses the QR and the other two routes use the `device_token` . But to **test** your firmware you will need to log into the Dashboard, because the user list your camera downloads only carries people with an enrolled face **assigned to the door of that camera** . If there are none, the list arrives empty (with the `__itsu_empty__` filler) and looks like a defect in your firmware when the system actually answered correctly. That is why you have your own user: so you can fix it yourself without waiting for us. 

|**Item**|**Value**|
|---|---|
|URL|`https://itsumw-dash-dev.idfactory.me`|
|User|`admin.evgeny`, administrator of the test customer|
|Initial password|`EvgenyDevMW.2026`·**It must be changed on first login**: the Dashboard requires it before letting you in|
|Second factor|none: the login asks for no verification code|

What you do with it: register people, **enroll their face from a photograph** , assign them to the door of your camera and watch the events your camera reports. You see the sites, doors, people, installations and events of the test customer, and nothing from other customers. 

The QRs you received are issued in Genie, the Id Factory activation portal. You do not log in there and need no account for it: this is only so you know where they come from. 

## **14. Verification CURLs** 

The commands in this section exercise the three contract routes and the errors most often seen during an installation. The same requests are also available as a **Postman collection** , in the `02-Postman` folder of this package (section 14.7), which is the comfortable way to run them all in one go instead of pasting them one by one (section 14.6). 

**How far the verification goes** , so you know what you can rely on and what you cannot: 

- **The twelve cases of 14.4** (the nine error cases and the three host-separation ones) were run against the Id Factory test environment on 2026-12-16 with version 1.5.4, by running those very commands with the Id Factory verification script (section 14.6). All twelve returned the code and the `detail` shown in the tables, and the script exited 0. 

- **The three** **`200` s of 14.1, 14.2 and 14.3 were not run against the test environment.** The full cycle needs an installation paired with its own hardware, and it was exercised against the camera simulator reference server instead. The bodies and codes published below come from the OpenAPI contract and from the service code, not from a run against DEV. 

The check is launched by hand: nothing triggers it automatically. 

So you will be the first to walk the full cycle against the test environment. If you find a difference, in either group, that is useful information: tell us. 

#### **What you need before you start:** 

- **Shell: bash or zsh** (Linux, macOS, or WSL on Windows). The commands use escaped quotes and, in the heartbeat, `$(date -u ...)` , which PowerShell and `cmd` do not interpret; section 14.3 has the PowerShell variant. 

- **Certificate.** Against the test environment the certificate is public and `curl` just works. If you ever point `-` 

- these commands at a Middleware on your own network, the certificate may be self-signed: that needs `k` , or they fail before reaching the service. 

- **Attempt cap.** FAILED pairing attempts are capped at 30 per minute per source IP and 10 per hour per installation (section 3). The codes that count as failures are 404, 409, 413, 415 and 422. One full pass over this section spends 1 of those 10 attempts for the example `installationId` ; that is why the `422` case in 14.4 uses a second non-existent id, so as not to spend two of the same one. Ten passes in an hour exhaust the budget and the answers turn into `429` , which is **not** a service failure but the cap doing its job. 

**The values below are EXAMPLES** , except the two URLs, which are the real ones of the test environment (section 13). They are examples because `installationId` , `device` and `device_token` belong to each terminal: there is no set of values that serves two integrators at once. Used as they are, pairing answers `404` (verified against the test environment: that `installationId` exists on no server, on purpose, so the commands can be run without touching anything) and the other two routes answer `401` : they prove the channel works, they do not return data. A `200` needs a real installation (a QR issued on the server that `serverLink` points to), the hardware that paired it, and the `device_token` returned by that pairing. Your Id Factory contact issues the QR for your test environment. 

Paste these variables in your terminal first and replace what applies: 

```
BASE="https://itsumw-dev.idfactory.me"                     # the serverLink of the QR (camera
        host)
```

```
DASH_BASE="https://itsumw-dash-dev.idfactory.me"           # Dashboard host, only for the three
        cases in 14.4 that name it
INSTALLATION_ID="0000000000000000000000ee"                 # EXAMPLE: installationId from the QR.
        This one exists on no server; a real one
                                                           # looks like 16e467fae6e2692c8255c33a
MAC="AA:BB:CC:DD:EE:FF"                                    # EXAMPLE: MAC of the terminal
SERIAL="10000000abcd1234"                                  # EXAMPLE: board serial, 16 hex digits
DEVICE_ID="3f9a2c7e5b184d6fa91c7e2b"                       # EXAMPLE: `device` field of the pair
        response
DEVICE_TOKEN="EXAMPLE_device_token_do_not_use_00000000000" # EXAMPLE: `device_token` field of
        that same response
```

### **14.1 Pairing (route 1)** 

```
curl -i -X POST "$BASE/installation/pair" \
  -H 'Content-Type: application/json' \
  -d "{\"installationId\":\"$INSTALLATION_ID\",\"mac\":\"$MAC\",\"serial\":\"$SERIAL\"}"
```

With a valid installation it answers `200` with the body of section 3 (that is where `device` and `device_token` come from). Repeating the command from the SAME `serial` and the SAME `mac` answers `200` again with a NEW token, up to 5 times per hour, and the previous token stops working; from different hardware it answers `409` . 

### **14.2 User list (route 2)** 

```
curl -i "$BASE/devices/$DEVICE_ID/users" \
  -H "Authorization: Bearer $DEVICE_TOKEN"
```

Answers `200` with one object per person enabled at that door (section 4). It never returns `{}` : with nobody at the door a single inactive `__itsu_empty__` record arrives instead. Every record carries `faceprints` with `version` 9 and 515 integers. 

### **14.3 Heartbeat with one event (route 3)** 

```
curl -i -X POST "$BASE/devices/$DEVICE_ID/status" \
  -H "Authorization: Bearer $DEVICE_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"status\":\"online\",\"metadata\":{\"app_version\":\"face-
        guard\",\"device_type\":\"F455\",\"user_count\":0,\"camera_available\":true,\"relay_avail
        able\":true,\"events\":[{\"event_id\":\"b2c4e6f8-1a3c-4d5e-8f90-
        2b4d6e8a0c1f\",\"type\":\"access_granted\",\"ts\":\"$(date -u +%Y-%m-
        %dT%H:%M:%SZ)\",\"user_id\":1,\"method\":\"card\"}]}}"
```

Answers `200` with `{"ok":true,"server_time":"..."}` . Sending the same `event_id` TWICE is safe and part of the contract: the server ignores it the second time and answers `200` again, so resending a batch after a lost response never duplicates events. 

The `event_id` must be a UUID. **An event whose** **`event_id` is not one is NOT stored, and the answer is still** **`200` with** **`ok:true` , but it lists it** : it carries `rejected_count` and `rejected_events` with the index, the offending identifier and the reason `EVENT_ID_INVALID` . Try it by changing the `event_id` of the command above to `no-es-uuid` : 

```
{"ok":true,"server_time":"2026-12-15T15:04:12Z","rejected_count":1,
 "rejected_events":[{"index":0,"event_id":"no-es-uuid","reason":"EVENT_ID_INVALID"}]}
```

That event is lost: resending it unchanged loses it again. If you generate those identifiers in the firmware, validate the format there and treat `rejected_events` as a firmware bug. 

In PowerShell the command above does not work ( `$(date ...)` and the escaped quotes are bash; also `curl` is an alias of `Invoke-WebRequest` , which is why `curl.exe` is invoked). The equivalent variant: 

```
$BASE         = "https://itsumw-dev.idfactory.me"
$DEVICE_ID    = "3f9a2c7e5b184d6fa91c7e2b"
$DEVICE_TOKEN = "EXAMPLE_device_token_do_not_use_00000000000"
$TS   = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$BODY = '{"status":"online","metadata":{"app_version":"face-
        guard","device_type":"F455","user_count":0,"camera_available":true,"relay_available":true
        ,"events":[{"event_id":"b2c4e6f8-1a3c-4d5e-8f90-
        2b4d6e8a0c1f","type":"access_granted","ts":"' + $TS + '","user_id":1,"method":"card"}]}}'
curl.exe -i -X POST "$BASE/devices/$DEVICE_ID/status" -H "Authorization: Bearer $DEVICE_TOKEN" -H
        "Content-Type: application/json" -d $BODY
```

### **14.4 Error cases** 

None of them needs credentials or creates anything. The code and the `detail` text are the ones in the tables of sections 3, 4 and 6. 

|**What it checks**|**Command**|**Response**|
|---|---|---|
|Wrong method on pairing|`curl -i -X GET "$BASE/installation/pair"`|`405 {"detail":"Method not allowed"}`|
|`Content-Type`that is not JSON|`curl -i -X POST "$BASE/installation/pair" -H 'Content-Type: text/plain' --data 'not json'`|`415 {"detail":"Unsupported media type"}`|
|Invalid field (with a second non-existent id, so as not to spend two attempts of the same one)|`curl -i -X POST "$BASE/installation/pair" -H 'Content-Type: application/json' -d " {\"installationId\":\"0000000000000000000000ff\",\"ma c\":\"not-a-mac\",\"serial\":\"$SERIAL\"}"`|`422 {"detail":"mac invalid"}`|
|Installation that does not exist on that server|`curl -i -X POST "$BASE/installation/pair" -H 'Content-Type: application/json' -d " {\"installationId\":\"$INSTALLATION_ID\",\"mac\":\"$M AC\",\"serial\":\"$SERIAL\"}"`|`404 {"detail":"Installation not found;generate a QR on this server"}`|
|User list without `Authorization`|`curl -i "$BASE/devices/$DEVICE_ID/users"`|`401 {"detail":"Missing bearer token"}`|
|User list with an unknown token|`curl -i "$BASE/devices/$DEVICE_ID/users" -H 'Authorization: Bearer unknown-token'`|`401 {"detail":"Invalid device token"}`|
|Wrong method on the user list|`curl -i -X POST "$BASE/devices/$DEVICE_ID/users" -H 'Content-Type: application/json' -d '{}'`|`405 {"detail":"Method not allowed"}`|
|Wrong method on the heartbeat|`curl -i -X GET "$BASE/devices/$DEVICE_ID/status"`|`405 {"detail":"Method not allowed"}`|
|Heartbeat without `Authorization`|`curl -i -X POST "$BASE/devices/$DEVICE_ID/status" -H 'Content-Type: application/json' -d '{"status":"online"}'`|`401 {"detail":"Missing bearer token"}`|

The next three cases check the host separation of a hosted deployment (section 12) and are the ones most often triggered by accident, by mixing up the two URLs of the same system. **Their body is not** 

**`{"detail":"..."}`** : these 404s come from the host, not from the camera channel, which is why they answer `{"code":"NOT_FOUND"}` . That difference is precisely the "wrong host" signal, as opposed to "the service is down". They do not apply to a local or on-premise Middleware: there is a single host there and Swagger is published next to the routes. 

|**What it checks**|**Command**|**Response**|
|---|---|---|
|The camera host does|`curl -i "$BASE/ItsuMiddleware/swagger/camera/swagger.json"`|`404`|
|not publish Swagger||`{"code":"NOT_F OUND"}`|
|The Dashboard host|`curl -i -X POST "$DASH_BASE/installation/pair" -H 'Content-Type:`|`404`|
|does not serve the|`application/json' -d "`|`{"code":"NOT_F`|
|camera routes|`{\"installationId\":\"$INSTALLATION_ID\",\"mac\":\"$MAC\",\"serial \":\"$SERIAL\"}"`|`OUND"}`|
|The Dashboard host|`curl -i "$DASH_BASE/ItsuMiddleware/swagger/camera/swagger.json"`|`200`with the|
|does publish the camera||OpenAPI|
|document||document|

### **14.5 Errors you cannot trigger with a command** 

Four codes from sections 3 and 6 need more than a `curl` . Here they are, in order of usefulness for whoever integrates the firmware: 

|**Code**|**How to trigger it**|
|---|---|
|`409`|Pair an installation, then repeat the pairing changing the `serial`or the `mac`. It is the most common|
|`Installation is`|error when a terminal is moved from one door to another, and you can trigger it with the commands in|
|`already paired;`|14.1 on your own.|
|`generate a new`||
|`QR`||
|`429 Too many attempts; wait and scan again`|Repeat the `404`case of 14.4 eleven times in a row with the same `installationId`within the same hour: the call that goes past the cap answers `429`.**Read the warning below before doing it.**|
|`413 Request too large`|On pairing, a body over 2048 bytes (full command below). On the heartbeat, over 2 MiB.|
|`410 Device removed`|**The only code that orders the identity and every faceprint to be deleted**(section 7). It is caused by removing the terminal, which is done from the Middleware Dashboard:**ask us to remove one of your** **terminals**at the moment you want to run the test, and the next heartbeat answers `410`(and keeps answering it afterwards). To use that terminal again you need another of the QRs you received.|

The full `413` command, with the 3000-character body that goes past the 2048-byte cap: 

```
curl -i -X POST "$BASE/installation/pair" \
  -H 'Content-Type: application/json' \
  -d "{\"installationId\":\"$(printf 'a%.0s' {1..3000})\"}"
```

**Before triggering the** **`429` , mind the side effect.** Those eleven repetitions leave that `installationId` blocked for an hour, and the example `installationId` is the same one used by the variable block, by 14.1 and by the `404` case of 14.4. While the block lasts, those three cases answer `429` instead of what the table documents, and request `4.5` of the Postman collection fails its assertion, over a service that is working fine. If you want to trigger the `429` without losing the rest of the section for an hour, do it with a third non-existent 

`installationId` of your own making (any 24 hex digits, `0000000000000000000000aa` for instance): the block is per installation, so it lands on one no other case uses. 

Codes `500` and `503` are not triggered on purpose: `503` shows up when the customer key is unavailable or the database does not answer, and `500` only on an unexpected error. In both cases the terminal keeps its events and retries. 

### **14.6 Every case in one go** 

To run the cases one after another, instead of pasting command after command, use the **Postman collection** of section 14.7. It carries the same requests with the expected code and `detail` already written as assertions, grouped in folders by stage of the cycle, and its folder 4 gathers the fourteen error cases. "Run collection" over that folder gives you in one go what these commands give one at a time, and it captures the `device_token` from the pair request on its own, with no copying by hand. 

On the Id Factory side these same cases are also stored as a runnable script, `docs/api/camera-curls.sh` , which **lives in the Middleware repository and does not ship in this package** : it is what we verify every version with before handing it over, and it is the run mentioned by "how far the verification goes" at the start of this section. It does the same as the Postman collection by a different route, which is why the package carries only one of the two. If having it would help you, ask your Id Factory contact for it. 

### **14.7 Postman collection** 

The same requests are in the `02-Postman` folder of this package, in `cameraapi.postman_collection.json` with its environment file `camera-api.postman_environment.json` (in the repository, both live in `docs/api/` ). The collection captures the `device_token` from the pair response on its own and reuses it on the other two routes, and it carries the error cases with their exact `detail` . 

Import both files together and pick the environment in the selector at the top right. **Fill in** **`installationId` ,** **`mac` and** **`serial` with those of YOUR installation** (the `installationId` is inside your QR) before sending the first request: they ship as `<<PASTE-...>>` placeholders precisely so that nothing runs against somebody else's installation. `deviceId` is filled in by the pairing request itself and `deviceToken` is empty in the file: that same request captures it and it is never written anywhere. 

Folder 4 carries fourteen error cases, and they cannot all be run equally early: 

|**Requests**|**When they can be run**|
|---|---|
|4.1 to 4.10|Right away, with nothing filled in: they need no credentials and no installation, and they create nothing. They are the nine error cases of 14.4 plus the `422`for an invalid serial|
|4.11 ( `409`)|Once you have an installation ALREADY paired: it sends `otherMac`and `otherSerial`against it so the server refuses it|
|4.12 ( `400`) and|After request 1.1, which is the one that fills in `deviceId`. The `410`also needs that terminal to be|
|4.14 ( `410`)|removed (section 14.5)|
|4.13 ( `403`)|With a real `deviceToken`from another terminal|

### **14.8 About the Swagger "Try it out" button** 

On a hosted deployment Swagger is published on the Dashboard host while the three camera routes only exist on the camera host: two different hosts on purpose (section 12). The "Try it out" button therefore fires a cross-origin call that the browser may block by CORS. To exercise the contract use the commands in this section: the OpenAPI document is the reference for the shape, these CURLs are the proof of the behaviour. 

## **15. The camera simulator** 

The package includes the **Itsu camera simulator** (version 1.1.2), a built web application that behaves like a terminal running the firmware: it reads the QR, pairs, downloads the user list, sends heartbeats with events and **logs every call to the Middleware with its equivalent curl and the server response** . Use it to compare what your firmware does with what a camera that already works does, and to see a contract error without having to trigger it on hardware. 

### **15.1 What is in each folder of the package** 

|**Folder**|**Contents**|
|---|---|
|`01-Manual/`|this manual in both languages: `camera-api.es.pdf`and `camera-api.en.pdf`|
|`02-Postman/`|the Postman collection and environment of section 14.7|
|`03-QR-Codes/`|one `.png`and one `.txt`per camera ( `EVG-ITSU-001`to `EVG-ITSU-100`): the PNG is the QR and the `.txt`is the same content as text|
|`04-Camera-`|the simulator: `index.html`, `assets/`and `HOW-TO-OPEN.txt`|
|`Simulator/`||

### **15.2 How to open it** 

**Double-clicking does not work:** `index.html` opened from disk shows a blank page, because the browser blocks ES modules and the stylesheet loaded from `file://` . It is not a defect of the application and it cannot be turned off. The folder has to be served over http, from INSIDE it: 

```
cd 04-Camera-Simulator
python3 -m http.server 8080
# Node.js alternative: npx --yes serve -l 8080 .
```

then open `http://127.0.0.1:8080/` in desktop Chrome, Edge or Safari. The same instruction is in `HOW-TOOPEN.txt` , inside that folder. 

The local server is needed for a second reason: the browser grants the **camera** (to read a QR or capture a face) only on `http://localhost` , `http://127.0.0.1` or over https. Opened any other way, the simulator reports that the camera is unavailable and the other two ways of loading the QR remain. 

One warning the application itself repeats in its "About" panel: in the web version the device token is reachable by any script of the same origin and by the browser developer tools. Use it against the test environment, not against a server with terminals in service. 

### **15.3 Where it points** 

The **Settings** button in the top bar opens the panel with the server URL (empty: the one from the installation QR is used), the board **serial** and the **MAC** the simulator identifies itself with when pairing, and the option to allow `http://` for local tests. Next to it are the language selector (Spanish, English and Hebrew with rightto-left reading) and the light/dark theme switch. 

If you leave the URL empty, the simulator uses the `serverLink` carried inside the QR, which for the QRs you received is the camera host of the test environment. 

### **15.4 How to load a QR** 

All of this is in the **"A. Installation and QR"** section of the test console (sections expand by clicking their title). There are three ways: 

1. **Pick the image file, which is the recommended one.** "Open QR image" opens the file picker: choose the `.png` of the camera you are using, in `03-QR-Codes` . It is the natural path, because you receive the 100 QRs as images. 

2. **Paste the content as text.** Open the `.txt` that goes with that same PNG, copy its content and paste it into "Paste the QR JSON here"; then "Use pasted QR". The file picker only accepts images, so the `.txt` is loaded this way and not through the previous one. 

3. **Show the printed QR to the computer camera** , with the device screen in installation mode. This needs the local server of 15.2 so that the browser grants the camera. 

With a valid QR the simulator pairs against the Middleware and the outcome appears under "Result"; with an invalid one it says why it rejected it, and calls nothing (same as the firmware, section 2). 

### **15.5 Where to see and copy the CURL and the response** 

In the **"J. Middleware calls"** section of the console. Every call (pairing, user list and heartbeat) is logged with its method and URL, a **"Request (curl)"** block with the runnable command, a **"Response"** block with the HTTP code, how long it took and the body, and the **"Copy curl"** and **"Copy response"** buttons. "Clear the log" empties it. 

**Errors are logged exactly like successes** , which is what helps most when debugging. A pairing against an installation that does not exist leaves this in the log, ready to paste into a terminal: 

```
curl -i -X POST 'https://itsumw-dev.idfactory.me/installation/pair' \
  -H 'Content-Type: application/json' \
  --data-raw
        '{"installationId":"0000000000000000000000ee","mac":"56:EE:70:15:26:0D","serial":"2f92e35
        f87c9a082"}'
```

with its `HTTP 404` response and the body `{"detail":"Installation not found; generate a QR on this server"}` . The `mac` and the `serial` are whichever ones you have configured at that moment (15.3). 

**The device token never appears on screen.** In the curls of the two authenticated routes it travels as `$ITSU_DEVICE_TOKEN` : export the token in your terminal before pasting the command. 

