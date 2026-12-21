# RSID Face Guard — Implementation Plan

**Code reconciliation and ordered task list**

| Item | Detail |
|---|---|
| Document ID | PLAN-FG-001 |
| Revision | 1.8 |
| Date | 2026-10-18 |
| Specification | [`SOFTWARE_REQUIREMENTS.md`](SOFTWARE_REQUIREMENTS.md) rev 1.6 |
| Basis | Static audit of the working tree. Evidence cites **file + symbol**, never line numbers — rev 1.1 used `file:line` and every reference rotted the moment [T1](#delivered) moved the session machine |
| Scope | Device application **and** the reference server (`server/`) |
| Delivery model | Small batches (B0..B14, [§3](#3-batches-and-device-validation)); each batch is device-validated by the owner before the next starts |
| Front-end | Web UI only. `gui_qt/` and `main_qt.py` were **deleted** on 2026-08-31 (rev 1.1 called them "frozen"). PySide6/QtWebEngine remains the runtime host of the web UI — the *widgets* front-end is what went away |

**How to read this.** [§1](#1-reconciliation-table) states, per requirement, what
the code does *today*. [§2](#2-task-list) is the live queue of remaining work,
plus a [Delivered](#delivered) roll-up of what has shipped.
[§3](#3-batches-and-device-validation) is the batch schedule and per-batch
device-validation checklists.

**New binding refactor (2026-10-18):** [§4](#4-installation-pairing-refactor)
plans the replacement of signed provisioning with the unsigned installation QR
and `POST /installation/pair`. It takes precedence over the older binding
design below for this work. It is a plan, not a claim that production code has
changed; §1 remains the historical reconciliation baseline.

Status legend: **✅ IMPLEMENTED** · **⚠️ PARTIAL** · **❌ MISSING** ·
**➖ DEPRECATED** (withdrawn in SRS rev 1.2, no work required).

---

## 1. Reconciliation table

### 1.1 Summary

| Area | ✅ | ⚠️ | ❌ | ➖ |
|---|---|---|---|---|
| FR-STATE (12) | 8 | 0 | 0 | 4 *(06/08/10/12)* |
| FR-MODE (11) | 9 | 0 | 2 | 0 |
| FR-SESS (8) | 7 | 1 | 0 | 0 |
| FR-FACE (7) | 6 | 1 | 0 | 0 |
| FR-CARD (6) | 5 | 1 | 0 | 0 |
| FR-OUT (6) | 6 | 0 | 0 | 0 |
| FR-DB (8) | 8 | 0 | 0 | 0 |
| FR-PROV (11) | 11 | 0 | 0 | 0 |
| FR-NET (5) | 4 | 1 | 0 | 0 |
| FR-HB (10) | 10 | 0 | 0 | 0 |
| FR-LOG (5) | 4 | 1 | 0 | 0 |
| FR-CAM (4) | 4 | 0 | 0 | 0 |
| FR-UI (12) | 8 | 1 | 1 | 2 *(02/10)* |
| FR-API (15) | 9 | 4 | 1 | 1 *(12)* |
| FR-DATA (7) | 7 | 0 | 0 | 0 |
| BR (7) | 6 | 1 | 0 | 0 |
| NFR (22) | 22 | 0 | 0 | 0 |
| **Total (156)** | **134** | **11** | **4** | **7** |

Active requirements: 149. **Compliance today: 134/149 = 90 %** (rev 1.5 stated
87 %; B13 closed FR-MODE-06/07/08/09 and FR-UI-01). Rev 1.3 stated
83 %; B7 closed FR-PROV-03 and NFR-14; the A7 ruling closed FR-DB-01 and
FR-DATA-01 without a code change; B9 closed FR-MODE-01. Rev 1.1's 72 % was measured against a
summary table whose FR-STATE row summed to 10 of 12 and whose FR-DATA row
contradicted its own detail section; both were corrected in rev 1.2.

### 1.2 Operating states — FR-STATE

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-STATE-01](SOFTWARE_REQUIREMENTS.md#fr-state-01) | ✅ | `provisioning/binding.py` `start_if_bound()` resumes from the persisted identity |
| [FR-STATE-02](SOFTWARE_REQUIREMENTS.md#fr-state-02) | ✅ | Revocation resets to init mode in-process — no identity + init active = deny-all (`binding.py` `_handle_revoked()`); see [FR-HB-10](#fr-hb-10-row) |
| [FR-STATE-03](SOFTWARE_REQUIREMENTS.md#fr-state-03) | ✅ | `session/controller.py` guards on `session_active` / `auth_in_progress` |
| [FR-STATE-04](SOFTWARE_REQUIREMENTS.md#fr-state-04) | ✅ | Full flow runs from the local cache; no server call on the door path |
| [FR-STATE-05](SOFTWARE_REQUIREMENTS.md#fr-state-05) | ✅ | `db/user_database.py` `get_user()` reads the in-memory cache |
| FR-STATE-06 | ➖ | Deprecated rev 1.2 |
| [FR-STATE-07](SOFTWARE_REQUIREMENTS.md#fr-state-07) | ✅ | Buffered in the ring, drained on ack (`provisioning/heartbeat.py` `_run()`) |
| FR-STATE-08 | ➖ | Deprecated rev 1.2 |
| [FR-STATE-09](SOFTWARE_REQUIREMENTS.md#fr-state-09) | ✅ | `db/user_database.py` `start_auto_sync()` background loop |
| FR-STATE-10 | ➖ | Deprecated rev 1.2 |
| [FR-STATE-11](SOFTWARE_REQUIREMENTS.md#fr-state-11) | ✅ | Only 410 raises `DeviceRevokedError` (`provisioning/client.py` `post_status()`) |
| FR-STATE-12 | ➖ | Deprecated rev 1.2 |

### 1.3 Operating modes — FR-MODE

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-MODE-01](SOFTWARE_REQUIREMENTS.md#fr-mode-01) | ✅ | **T4 done (B9).** The mode is assigned server-side: `device_mode` on `GenerateQRRequest` (a `Literal` excluding `time_registry`) → `tokens` → `devices` → `RegisterResponse` → `DeviceIdentity.device_mode` → `main_web._apply_provisioned_mode()` → `config.set_device_mode()`, applied before the card reader is built. Falls back to `config.py` when unbound or when the identity carries no mode. `face_policy` moved to [T8](#t8) (`time_registry`-only) |
| [FR-MODE-02](SOFTWARE_REQUIREMENTS.md#fr-mode-02) | ✅ | `face_auth/auth_service.py` `card_is_registered()` — DB-only check, no camera |
| [FR-MODE-03](SOFTWARE_REQUIREMENTS.md#fr-mode-03) | ✅ | **T7 done.** `controller.on_card_detected()` routes to `_handle_card_only()`: DB + `active` check, relay pulse off the UI thread, result hold, no session and no preview. *Consistency nit closed in [T4](#t4) (B9)* — the branch now calls `config.mode_is_card_only()` rather than reading `DEVICE_MODE` directly |
| [FR-MODE-04](SOFTWARE_REQUIREMENTS.md#fr-mode-04) | ✅ | `auth_service.py` `authenticate_with_card_and_face()` — 1:1 against the cardholder |
| [FR-MODE-05](SOFTWARE_REQUIREMENTS.md#fr-mode-05) | ✅ | `auth_service.py` `authenticate_face_only()`, gated by `config.mode_uses_tap_to_wake()` via `controller.py` `on_user_tapped()`; `face_only` is now a first-class `DEVICE_MODE` (rev 1.5) and skips reader init in `main_web.py` / `gui_web/web_window.py` |
> ✅ **`time_registry` boots (T8a retired, B13).** The `NotImplementedError`
> guard in `config.py` is **deleted** — the mode now has a real branch
> (`controller._handle_time_registry()`), is selectable in the dashboard
> **Add a device** form, and is accepted by `POST /devices/generate-qr`.

| [FR-MODE-06](SOFTWARE_REQUIREMENTS.md#fr-mode-06) | ✅ | **T8 done (B13).** The `demo_ui/app.js` IN/OUT toggle is **functional**: each press pushes `pyBridge.directionChanged(...)` and `controller.set_direction()` stores it. `WebSessionView.show_idle()` enables the control in this mode only. *Deviation:* the selection is **sticky**, not latched-with-timeout — `DIRECTION_SELECT_TIMEOUT_SEC` is not implemented, see [D22](SOFTWARE_REQUIREMENTS.md#d22) |
| [FR-MODE-07](SOFTWARE_REQUIREMENTS.md#fr-mode-07) | ✅ | **T8 done (B13).** `_handle_time_registry()` emits `attendance_event {user_id, direction, ts, method="card"}` via `observability/events.py` (`ATTENDANCE_EVENT`). *Deviation:* only the `none` face policy exists; `verify` is not implemented → [D22](SOFTWARE_REQUIREMENTS.md#d22) |
| [FR-MODE-08](SOFTWARE_REQUIREMENTS.md#fr-mode-08) | ✅ | **T8 done (B13).** Blocked at two levels: the handler never calls the relay, **and** `gui_web/web_window.py` passes `relay=None` to the controller in this mode. `test_card_records_attendance_without_relay_or_camera` asserts `relay.pulses == 0` with a live relay attached |
| [FR-MODE-09](SOFTWARE_REQUIREMENTS.md#fr-mode-09) | ✅ | Attendance rides the same `events.emit()` ring and `event_id` idempotency as every other event |
| [FR-MODE-10](SOFTWARE_REQUIREMENTS.md#fr-mode-10) | ❌ | No durable disk queue — `observability/durable_queue.py` does not exist; attendance rides the bounded `deque` in `observability/events.py`, so a check-in is lost on a power-cut and evictable under a long outage → **[T5b](#t5b)** |
| [FR-MODE-11](SOFTWARE_REQUIREMENTS.md#fr-mode-11) | ❌ | Pointer to [FR-API-15](#fr-api-15-row) — the server still has no attendance journal → **[T8s](#t8s)** |

### 1.4 Session orchestration — FR-SESS

All session logic now lives in `session/controller.py`; `gui_web/web_window.py`
holds only the `WebSessionView` adapter, `QtScheduler` and platform glue.

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-SESS-01](SOFTWARE_REQUIREMENTS.md#fr-sess-01) | ✅ | `gui_web/frame_server.py` `WebServer` + `CameraStreamer` serve page and MJPEG from one loopback origin |
| [FR-SESS-02](SOFTWARE_REQUIREMENTS.md#fr-sess-02) | ✅ | Preview paused at construction (`GUIWeb.__init__`), resumed per session in `controller.start_session()` |
| [FR-SESS-03](SOFTWARE_REQUIREMENTS.md#fr-sess-03) | ⚠️ | **Half done (B10).** (b) ✅ closed by T9(2): `on_card_detected()` now returns early on `_init_mode_active`, so a card tap during the QR window no longer starts a session (`test_init_mode_card_does_not_start_session`). (a) ⚠️ **still open** — no different-card pre-emption: the card flag clears in `controller._end_session()`, which the result hold schedules, so reads stay suppressed through the hold → **[T9a](#t9a) (deferred)** |
| [FR-SESS-04](SOFTWARE_REQUIREMENTS.md#fr-sess-04) | ✅ | `controller.py` retry/timeout handles; card session ends on first mismatch in `_on_auth_complete()` (BR-05) |
| [FR-SESS-05](SOFTWARE_REQUIREMENTS.md#fr-sess-05) | ✅ | `controller._authenticate()` skips a tick while `_auth_in_progress` |
| [FR-SESS-06](SOFTWARE_REQUIREMENTS.md#fr-sess-06) | ✅ | `_cancel_session_timers()` runs before every result render in `_on_auth_complete()` |
| [FR-SESS-07](SOFTWARE_REQUIREMENTS.md#fr-sess-07) | ✅ | `_run_authentication()` on a worker thread → `QtScheduler.post_to_ui()` → `_SignalBridge` |
| [FR-SESS-08](SOFTWARE_REQUIREMENTS.md#fr-sess-08) | ✅ | `controller._end_session()` pauses preview, clears the card flag, returns to idle |

### 1.5 Face authentication — FR-FACE

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-FACE-01](SOFTWARE_REQUIREMENTS.md#fr-face-01) | ✅ | `auth_service.AuthService.__init__` connects; 1:1 `authenticate_with_card_and_face()`, 1:N `authenticate_face_only()` |
| [FR-FACE-02](SOFTWARE_REQUIREMENTS.md#fr-face-02) | ✅ | `authenticate_with_card_and_face()` matches only the cardholder's stored faceprints |
| [FR-FACE-03](SOFTWARE_REQUIREMENTS.md#fr-face-03) | ✅ | **T12 done.** One decision line per path: `1:1 decision: card=… sdk_success=… score=… threshold=… -> GRANT/DENY`, and the 1:N equivalent |
| [FR-FACE-04](SOFTWARE_REQUIREMENTS.md#fr-face-04) | ✅ | **T2 done.** `auth_service.py` emits `auth_matched` only and imports just `disconnect_relay`; `controller._open_access_point()` actuates |
| [FR-FACE-05](SOFTWARE_REQUIREMENTS.md#fr-face-05) | ✅ | Distinct denial reasons: `face_extraction_failed`, `no_faceprints_on_file`, `face_mismatch`, `no_match`, `user_inactive` |
| [FR-FACE-06](SOFTWARE_REQUIREMENTS.md#fr-face-06) | ✅ | **T9(3) done (B10).** The backoff gate now also fronts `authenticate_with_card_and_face()`, mirroring the face-only path, and the new `AuthService.biometric_unavailable()` helper surfaces the condition to the UI. Tests: `face_auth/tests/test_backoff_gate.py` (4) |
| [FR-FACE-07](SOFTWARE_REQUIREMENTS.md#fr-face-07) | ✅ | Every exception path returns a deny tuple |

### 1.6 Card reader — FR-CARD

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-CARD-01](SOFTWARE_REQUIREMENTS.md#fr-card-01) | ✅ | `hardware/card_reader_api.py` selects the backend from `config.CARD_READER_BACKEND` |
| [FR-CARD-02](SOFTWARE_REQUIREMENTS.md#fr-card-02) | ✅ | `auth_service.start_card_monitoring()` daemon loop; never touches the UI thread |
| [FR-CARD-03](SOFTWARE_REQUIREMENTS.md#fr-card-03) | ✅ | 2 s per-card cooldown inside the monitor loop |
| [FR-CARD-04](SOFTWARE_REQUIREMENTS.md#fr-card-04) | ⚠️ | ✅ *as coded*, but the SRS requires reads to resume **during** the result hold so a different card can pre-empt it. `mark_card_session_done()` is only called from `controller._end_session()`, which the hold schedules → **[T9a](#t9a) (deferred)**, with [FR-SESS-03](SOFTWARE_REQUIREMENTS.md#fr-sess-03)(a). *(Rev 1.1 marked this ✅ while documenting the same gap two lines later.)* |
| [FR-CARD-05](SOFTWARE_REQUIREMENTS.md#fr-card-05) | ✅ | `card_is_registered()` gate; separate `on_card_detected` / `on_card_rejected` callbacks |
| [FR-CARD-06](SOFTWARE_REQUIREMENTS.md#fr-card-06) | ✅ | Monitor loop logs, emits `hardware_error` (`where="card_monitor"`), sleeps and continues |

### 1.7 Access output — FR-OUT

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-OUT-01](SOFTWARE_REQUIREMENTS.md#fr-out-01) | ✅ | `config.RELAY_*`; `hardware/relay_api.RelayController.initialize()` |
| [FR-OUT-02](SOFTWARE_REQUIREMENTS.md#fr-out-02) | ✅ | `controller._open_access_point()` pulses off the UI thread; `open_door(seconds=3.0)` default |
| [FR-OUT-03](SOFTWARE_REQUIREMENTS.md#fr-out-03) | ✅ | `relay_api.RelayController.open_door()` emits `relay_opened` |
| [FR-OUT-04](SOFTWARE_REQUIREMENTS.md#fr-out-04) | ✅ | Wiegand-tx init failure non-fatal in `AuthService.__init__` |
| [FR-OUT-05](SOFTWARE_REQUIREMENTS.md#fr-out-05) | ✅ | `RelayController.initialize()` degrades gracefully when lgpio/pin is unavailable |
| [FR-OUT-06](SOFTWARE_REQUIREMENTS.md#fr-out-06) | ✅ | **T2 done.** `access_granted` only after a successful pulse; a failed/raising pulse yields `access_output_failed` (`controller._on_auth_complete()`) |

### 1.8 User DB & sync — FR-DB

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-DB-01](SOFTWARE_REQUIREMENTS.md#fr-db-01) | ✅ | Atomic write ✅ (`db/local_provider.py` `save_all()`); schema v2 ✅ (`remote_provider._add_if_valid()` requires `user_id`, normalises `active`). `faceprints` is a **dict, not a list** — accepted per [A7](SOFTWARE_REQUIREMENTS.md#a7): every user always has exactly one stored faceprint, so the one-per-user shape is sufficient. Multi-faceprint re-enrolment deferred → [T3b](#t3b) |
| [FR-DB-02](SOFTWARE_REQUIREMENTS.md#fr-db-02) | ✅ | Local membership authorises; `permission_level` never gates |
| [FR-DB-03](SOFTWARE_REQUIREMENTS.md#fr-db-03) | ✅ | `user_database.start_auto_sync()` on `DB_SYNC_INTERVAL_SEC` |
| [FR-DB-04](SOFTWARE_REQUIREMENTS.md#fr-db-04) | ✅ | `get_user()` / `get_all_users()` read the cache only |
| [FR-DB-05](SOFTWARE_REQUIREMENTS.md#fr-db-05) | ✅ | `remote_provider.load_all()` + `_parse_users()`; a failed fetch is a no-op in `sync_from_remote()` |
| [FR-DB-06](SOFTWARE_REQUIREMENTS.md#fr-db-06) | ✅ | All four events emitted from `db/remote_provider.py` |
| [FR-DB-07](SOFTWARE_REQUIREMENTS.md#fr-db-07) | ✅ | Skipped while unbound, and **re-armed on bind** via `attach_remote()` / `AuthService.enable_remote_sync()` — see [Delivered #12](#delivered) |
| [FR-DB-08](SOFTWARE_REQUIREMENTS.md#fr-db-08) | ✅ | `sync_from_remote()` full replace + `db_users_revoked` |

### 1.9 Provisioning & QR trust — FR-PROV

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-PROV-01](SOFTWARE_REQUIREMENTS.md#fr-prov-01) | ✅ | **T16 done.** `controller.start_init_mode()` always enters and emits `init_mode_entered`, then either runs the scan window or ends at delay 0; called unconditionally from `GUIWeb._on_load_finished()`. `INIT_MODE_ENABLED` was removed later: an unpaired device stays in init mode until paired, a paired one scans for `INIT_MODE_DURATION_SEC` |
| [FR-PROV-02](SOFTWARE_REQUIREMENTS.md#fr-prov-02) | ✅ | Envelope schema documented and parsed in `qr_scanner/qr_scanner.py` |
| [FR-PROV-03](SOFTWARE_REQUIREMENTS.md#fr-prov-03) | ✅ | **T19 done (B7).** All four offline checks present in `QRScanner._verify()`; the in-process `_seen_nonces` set is **deleted** — replay protection is server-side on the single-use token (SRS rev 1.2). `nonce` is still parsed and forwarded to registration. Closes SRS [D12](SOFTWARE_REQUIREMENTS.md#d12) |
| [FR-PROV-04](SOFTWARE_REQUIREMENTS.md#fr-prov-04) | ✅ | `_load_public_keys()`; an empty trust store rejects all |
| [FR-PROV-05](SOFTWARE_REQUIREMENTS.md#fr-prov-05) | ✅ | Warning vs `SECURITY:` error inside `_verify()`; `qr_accepted` / `qr_rejected` from `scan()` |
| [FR-PROV-06](SOFTWARE_REQUIREMENTS.md#fr-prov-06) | ✅ | **T11 done.** `EXPECTED_COMMAND` check in `_verify()`, benign classification |
| [FR-PROV-07](SOFTWARE_REQUIREMENTS.md#fr-prov-07) | ✅ | `provisioning/network.apply()` then `client.register()`, off the UI thread via `binding.bind_async()` |
| [FR-PROV-08](SOFTWARE_REQUIREMENTS.md#fr-prov-08) | ✅ | `GUIWeb._on_binding_result()` holds 3 s ok / 6 s fail; reason surfaced from `client.register()` |
| [FR-PROV-09](SOFTWARE_REQUIREMENTS.md#fr-prov-09) | ✅ | **T10 done.** `identity.save()` creates the temp file `0o600` via `os.open` and re-asserts the mode after `os.replace`; gitignored |
| [FR-PROV-10](SOFTWARE_REQUIREMENTS.md#fr-prov-10) | ✅ | `binding._bind()` replaces the prior identity (device side) |
| [FR-PROV-11](SOFTWARE_REQUIREMENTS.md#fr-prov-11) | ✅ | Token not persisted by `DeviceIdentity` |

### 1.10 Network profile — FR-NET

[FR-NET-01](SOFTWARE_REQUIREMENTS.md#fr-net-01)/[02](SOFTWARE_REQUIREMENTS.md#fr-net-02)/[04](SOFTWARE_REQUIREMENTS.md#fr-net-04)/[05](SOFTWARE_REQUIREMENTS.md#fr-net-05)
✅ — `provisioning/network.py` `apply()`, `_have_nmcli()`, `_is_connected()`, bounded timeouts throughout.

[FR-NET-03](SOFTWARE_REQUIREMENTS.md#fr-net-03) ⚠️ — **T15 shipped, but the
tree has drifted.** The default is specified as
`config.APPLY_NETWORK_PROFILE = False` so a dev machine is never reconfigured;
the working tree currently has **`True`** (`config.py`). `server/tests/conftest.py`
pins it off for the test run, so the suite is unaffected, but a dev laptop
running `main_web.py` with a `wifi` QR *would* be reconfigured. **Restore
`False`** → see [D17](SOFTWARE_REQUIREMENTS.md#d17).

### 1.11 Heartbeat & telemetry — FR-HB

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-HB-01](SOFTWARE_REQUIREMENTS.md#fr-hb-01)..[04](SOFTWARE_REQUIREMENTS.md#fr-hb-04) | ✅ | `heartbeat.HeartbeatWorker.start()` / `_run()` / `_collect()`; `events.emit()` |
| [FR-HB-05](SOFTWARE_REQUIREMENTS.md#fr-hb-05) | ✅ | **T5a done (B4).** Ack **by `event_id`**, never by position — `events.ack(event_ids)`, called from `heartbeat._run()` and `binding._flush_events()` |
| [FR-HB-06](SOFTWARE_REQUIREMENTS.md#fr-hb-06)..[09](SOFTWARE_REQUIREMENTS.md#fr-hb-09) | ✅ | uuid4 `event_id` in `emit()`; `_MAX_EVENTS = 200` drop-oldest; backoff in `_run()`; shutdown flush in `binding.shutdown()` |
| [FR-HB-10](SOFTWARE_REQUIREMENTS.md#fr-hb-10) <a id="fr-hb-10-row"></a> | ✅ | **T6 done (B5); step 6 settled by T20 (B7).** `binding._handle_revoked()`: emit + flush `device_revoked` while bound → stop heartbeat/sync → delete identity → purge user DB incl. faceprints → in-process return to init mode. SRS rev 1.6 reworded step 6 to specify that in-process reset, so code and spec now agree; [D21](SOFTWARE_REQUIREMENTS.md#d21) closed |

### 1.12 Logging & storage — FR-LOG

[FR-LOG-01](SOFTWARE_REQUIREMENTS.md#fr-log-01)/[02](SOFTWARE_REQUIREMENTS.md#fr-log-02)/[03](SOFTWARE_REQUIREMENTS.md#fr-log-03)/[05](SOFTWARE_REQUIREMENTS.md#fr-log-05)
✅ — `observability/logging_setup.py` `setup_logging()` + `install_native_log_bridge()`;
`storage_monitor.check_storage()` / `get_storage_metadata()`.

[FR-LOG-04](SOFTWARE_REQUIREMENTS.md#fr-log-04) ✅ — **T15 done.**
`network.apply()` sets the Wi-Fi passphrase via `nmcli connection edit` fed on
stdin (`_store_psk()`) instead of passing it on the `nmcli` argv, so it never
appears in the process list; `psk-flags 0` also makes the secret
system-owned and durable across reboot/reauth.

### 1.13 Camera — FR-CAM

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-CAM-01](SOFTWARE_REQUIREMENTS.md#fr-cam-01) | ✅ | `hardware/camera_preview.PreviewController` background thread with `pause()` / `resume()` / `restart()`, feeding both the UI and the QR scanner |
| [FR-CAM-02](SOFTWARE_REQUIREMENTS.md#fr-cam-02) | ✅ | `frame_server.CameraStreamer` + `WebServer._stream_mjpeg()` re-serve frames as MJPEG on the loopback origin |
| [FR-CAM-03](SOFTWARE_REQUIREMENTS.md#fr-cam-03) | ✅ | JS stall watchdog in the `gui_web/web_window.py` bridge JS reconnects a stalled `<img>` |
| [FR-CAM-04](SOFTWARE_REQUIREMENTS.md#fr-cam-04) | ✅ | Extraction pause/resume around each attempt in `controller._run_authentication()` |

### 1.14 User interface — FR-UI

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-UI-01](SOFTWARE_REQUIREMENTS.md#fr-ui-01) | ✅ | **T8 done (B13).** All screens exist, including the IN/OUT selection: `demo_ui/index.html` `#attendance` is a **functional** toggle wired through `Bridge.directionChanged()` to `controller.set_direction()`, shown only in `time_registry` via `DeviceUI.set_attendance_enabled()` |
| FR-UI-02 | ➖ | Deprecated rev 1.2 |
| [FR-UI-03](SOFTWARE_REQUIREMENTS.md#fr-ui-03) | ✅ | `WebSessionView.show_idle()` returns to the screensaver, overriding the JS default |
| [FR-UI-04](SOFTWARE_REQUIREMENTS.md#fr-ui-04)..[08](SOFTWARE_REQUIREMENTS.md#fr-ui-08) | ✅ | `controller.on_card_rejected()` (no camera), `_on_auth_complete()` denial branches, `on_user_tapped()` gated on `config.mode_uses_tap_to_wake()` (`face_only` only); generic failure text in `demo_ui/app.js` |
| [FR-UI-09](SOFTWARE_REQUIREMENTS.md#fr-ui-09) | ✅ | Keypad path **removed outright** (rev 1.5): markup, styles, JS state machine and `Bridge.codeSubmitted()` all deleted; no hardcoded code constant remains → **[T18](#t18)** done |
| FR-UI-10 | ➖ | Deprecated rev 1.2 |
| [FR-UI-11](SOFTWARE_REQUIREMENTS.md#fr-ui-11) | ✅ | `config.KIOSK_BORDERLESS` / `RUN_ON_REAL_SCREEN`; `GUIWeb._place_on_small_display()` |
| [FR-UI-12](SOFTWARE_REQUIREMENTS.md#fr-ui-12) | ✅ | **T9(4) done (B10).** Real slate screen, no longer a stub: `controller._biometric_unavailable()` drives a `show_unavailable` branch in `_on_auth_complete()`; `demo_ui/app.js` renders an `"unavailable"` case with `--slate-dark/--slate-light` tokens; `WebSessionView.show_unavailable()` no longer aliases `failed()` |

### 1.15 Server contract — FR-API

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-API-01](SOFTWARE_REQUIREMENTS.md#fr-api-01)/[02](SOFTWARE_REQUIREMENTS.md#fr-api-02)/[03](SOFTWARE_REQUIREMENTS.md#fr-api-03)/[05](SOFTWARE_REQUIREMENTS.md#fr-api-05)/[06](SOFTWARE_REQUIREMENTS.md#fr-api-06) | ✅ | `client.register()` / `post_status()`; `server/main.py` `register_device()`, `get_device_users()`, `post_status()`; `server/signing.py`; no `verify=False` in repo code |
| [FR-API-04](SOFTWARE_REQUIREMENTS.md#fr-api-04) | ⚠️ | Timeouts ✅, but `client.post_status()` branches only network / 410 / not-ok — 4xx and 5xx are treated alike → **[T13](#t13)** |
| [FR-API-07](SOFTWARE_REQUIREMENTS.md#fr-api-07) | ⚠️ | Single-use tokens + actionable reasons ✅, but `register_device()` mints `str(uuid.uuid4())` on every call, so re-registration **creates a new device row** and the old binding lingers → **[T14](#t14)** |
| [FR-API-08](SOFTWARE_REQUIREMENTS.md#fr-api-08) | ⚠️ | *New row — untracked in rev 1.1.* Re-registration must **replace** the prior binding; the server does not (same root cause as FR-API-07) → **[T14](#t14)** |
| [FR-API-09](SOFTWARE_REQUIREMENTS.md#fr-api-09)/[10](SOFTWARE_REQUIREMENTS.md#fr-api-10)/[11](SOFTWARE_REQUIREMENTS.md#fr-api-11)/[14](SOFTWARE_REQUIREMENTS.md#fr-api-14) | ✅ | `heartbeat._run()` acks on 2xx only; `server/main.py` `_ingest_events()` insert-or-ignore, `post_status()` 410 tombstone; `remote_provider._add_if_valid()` skips-and-counts |
| FR-API-12 | ➖ | Deprecated rev 1.2 |
| [FR-API-13](SOFTWARE_REQUIREMENTS.md#fr-api-13) | ⚠️ | Per-device scoping exists (`get_device_users()`, `user_store.get_for_device()`), but every new device is seeded from the **same default template** (`user_store.load_default_template()`) — not real door scoping → **[T14](#t14)** |
| [FR-API-15](SOFTWARE_REQUIREMENTS.md#fr-api-15) <a id="fr-api-15-row"></a> | ❌ | **Device half done (B13), server half open.** The device now emits `attendance_event` and the generic `_ingest_events()` path will store it in the events table, but there is no attendance-specific persistence and no per-user working-hours journal — `attendance` has no dedicated hits under `server/` → **[T8s](#t8s)** |

### 1.16 Data model — FR-DATA

| ID | Status | Evidence / gap |
|---|---|---|
| [FR-DATA-01](SOFTWARE_REQUIREMENTS.md#fr-data-01) | ✅ | Faceprint validity checked (`remote_provider._is_valid_faceprints()`) and `active` enforced on both auth paths ✅. Stored as a single **dict** rather than a list — accepted per [A7](SOFTWARE_REQUIREMENTS.md#a7): every enrolled user always carries a faceprint, so "≥1 entry" holds by construction and the empty-list case does not arise. Multi-faceprint re-enrolment deferred → [T3b](#t3b) |
| [FR-DATA-02](SOFTWARE_REQUIREMENTS.md#fr-data-02) | ✅ | Never logged; deleted on revocation via `UserDatabase.clear()` (faceprints live in the one JSON cache) |
| [FR-DATA-03](SOFTWARE_REQUIREMENTS.md#fr-data-03) | ✅ | **T10 done.** Atomic + `0600` + deleted on revocation (`identity.save()` / `clear()`) |
| [FR-DATA-04](SOFTWARE_REQUIREMENTS.md#fr-data-04) | ✅ | `identity.load()` tolerates unknown keys |
| [FR-DATA-05](SOFTWARE_REQUIREMENTS.md#fr-data-05) | ✅ | `events.emit()` stamps `event_id`, `type`, UTC `ts` |
| [FR-DATA-06](SOFTWARE_REQUIREMENTS.md#fr-data-06) | ✅ | All access events carry `user_id` only — no name, no raw card id (`AuthService.last_user_id` → `controller`); an unregistered tap emits `reason="card_unregistered"` with no user fields |
| [FR-DATA-07](SOFTWARE_REQUIREMENTS.md#fr-data-07) | ✅ | `active` normalised at sync (defaults `True` when absent) and enforced both paths: card tap → `user_inactive`, face match → record skipped |

### 1.17 Business rules — BR

*New section: rev 1.1 tallied `BR (7)` in its summary but had no detail table,
so BR-04's gap was visible only inside the FR-SESS row.*

| ID | Status | Evidence / gap |
|---|---|---|
| [BR-01](SOFTWARE_REQUIREMENTS.md#br-01) | ✅ | Local membership = authorisation; sound because the server door-scopes ([FR-API-13](SOFTWARE_REQUIREMENTS.md#fr-api-13)) |
| [BR-02](SOFTWARE_REQUIREMENTS.md#br-02) | ✅ | `card_is_registered()` gate before any preview |
| [BR-03](SOFTWARE_REQUIREMENTS.md#br-03) | ✅ | SDK success **or** score ≥ `CUSTOM_THRESHOLD`, logged per decision (T12) |
| [BR-04](SOFTWARE_REQUIREMENTS.md#br-04) | ⚠️ | Same-card cooldown ✅, but a **different** card during a result hold is swallowed rather than pre-empting → **[T9a](#t9a) (deferred)**. Not a safety defect: a swallowed tap is a retry, never an unintended unlock |
| [BR-05](SOFTWARE_REQUIREMENTS.md#br-05) | ✅ | Card session shows the denial once and returns to idle (`_on_auth_complete()`) |
| [BR-06](SOFTWARE_REQUIREMENTS.md#br-06) | ✅ | All error paths deny; a failed pulse yields `access_output_failed`, not a grant |
| [BR-07](SOFTWARE_REQUIREMENTS.md#br-07) | ✅ | Revocation purges user data and denies all (T6) |

### 1.18 Non-functional — NFR

Mostly ✅ — threading `NFR-01`, responsiveness `NFR-02..04` (incl. the
`PREVIEW_LEAD_IN_MS` lead-in), offline `NFR-05..08`, atomic writes `NFR-09/10`,
shutdown watchdog `NFR-11` in `main_web.py` `main()`, security
`NFR-12/13/15..18`, maintainability `NFR-20/22`.

| ID | Status | Gap |
|---|---|---|
| [NFR-14](SOFTWARE_REQUIREMENTS.md#nfr-14) | ✅ | **T19 done (B7).** No nonce state on the device; replay protection is server-side per rev 1.2 |
| [NFR-19](SOFTWARE_REQUIREMENTS.md#nfr-19) | ✅ | **T1 + Qt removal.** One state machine in `session/controller.py`, dependent only on the `SessionView`/`Scheduler` protocols; `session/tests/` (27 cases) exercises it with no Qt, browser or `rsid_py` |
| [NFR-21](SOFTWARE_REQUIREMENTS.md#nfr-21) | ✅ | **T17 done.** `face-guard.service` runs `main_web.py` with `Restart=always` and the `rpi_py_build_lib` `LD_LIBRARY_PATH`; the dead `docs/rsid-host-mode.service` was deleted. *(T20 reworded the revocation clause: the reset is in-process and does not restart the service.)* |

### 1.19 Architecture baseline as delivered

Rev 1.1 opened with two findings that drove the task ordering. **Both are now
resolved**, and the ordering they justified has happened — recorded here as the
baseline every remaining task builds on:

- **One session state machine.** `session/controller.py` owns session lifecycle,
  timers, triggers, result holds, auth dispatch and init mode, behind
  `session/view.py` (`SessionView`) and `session/scheduler.py`.
  `gui_web/web_window.py` is a view adapter. *(Was: duplicated across
  `gui_web` and the now-deleted `gui_qt`.)*
- **Decision separated from actuation.** `face_auth/auth_service.py` recognises
  and emits `auth_matched`; the controller decides, pulses the relay, and only
  then emits `access_granted`. *(Was: the biometric layer opened the relay.)*

> **Downstream contract — read before T8/T5b.** `access_granted` is emitted
> **post-pulse by the controller**, not by `auth_service`. Any new consumer —
> attendance ([T8](#t8)), grant-driven telemetry ([T5b](#t5b)) — must key off
> the controller's `access_granted` / `access_output_failed` and treat
> `auth_matched` as a decision breadcrumb only.

---

## 2. Task list

Live queue: **6 open tasks**. Delivered work is rolled up in
[Delivered](#delivered). The `Depends on` column lists only *open*
dependencies — everything else has shipped.

| # | Task | Scope | Depends on | Requirements |
|---|---|---|---|---|
| [T9](#t9) | Session edge cases + unavailable screen | device | ✅ **DONE (B10)** | FR-SESS-03(b), FR-FACE-06, FR-UI-12 |
| [T9a](#t9a) | Different-card pre-emption | device | **DEFERRED** | FR-SESS-03(a), FR-CARD-04, BR-04 |
| [T5b](#t5b) | Durable event queue | device | — | FR-MODE-10 |
| [T8](#t8) | `time_registry` mode (device half) | device | ✅ **DONE (B13)** | FR-MODE-06..09, FR-UI-01 |
| [T8b](#t8b) | `face_policy` + `DIRECTION_SELECT_TIMEOUT_SEC` | device | — | FR-MODE-06/07 (D22) |
| [T8s](#t8s) | Attendance intake + journal (server half) | server | — | FR-MODE-11, FR-API-15 |
| [T13](#t13) | HTTP error classification | device | — | FR-API-04 |
| [T14](#t14) | Server rebinding + door scoping | server | — | FR-API-07/08/13 |

Delivered since rev 1.5: [T8](#t8) `time_registry` device half — which also
**retires [T8a](#t8a)**, the boot guard it was blocked behind.

### Phase A — Hygiene and open decisions

#### <a id="t19"></a>T19. Remove the device-side nonce set — ✅ **DONE (B7)**

**Why now.** SRS rev 1.2 moved replay protection server-side: the provisioning
token is one-time ([FR-API-07](SOFTWARE_REQUIREMENTS.md#fr-api-07)), so a
replayed QR passes local checks and is refused at registration. The surviving
`_seen_nonces` set is dead weight *and* misleading — it is process-local, so it
gives no protection across a restart while looking like it does.

**Do.** Delete `_seen_nonces` and its rejection branch from
`qr_scanner.QRScanner` (`__init__` and `_verify()`). Keep the `nonce` field
parsed and forwarded to registration. Update the module docstring, which still
lists "replayed nonce" among the SECURITY-level rejections.

**Files.** `qr_scanner/qr_scanner.py`.

**Accept.** No nonce state on the device; the same QR presented twice passes
local verification both times and is refused by the server the second time with
an actionable reason. SRS [D12](SOFTWARE_REQUIREMENTS.md#d12) closes.

---

#### <a id="t20"></a>T20. Resolve D21 — revocation restart semantics — ✅ **DONE (B7, option (a))**

**The conflict.** [FR-HB-10](SOFTWARE_REQUIREMENTS.md#fr-hb-10) step 6 requires
an orderly **self-restart under systemd**. The build performs an **in-process**
return to init mode (`controller.start_init_mode()`, the same entry point used at
boot) — which was the design approved for T6, and which is deny-all and needs no
reboot, but is not what the spec says.

**Do.** Pick one and make the document and the code agree:

- **(a) Spec follows code** — reword FR-HB-10 step 6, the §3 state diagram
  (`Revoked --> InitMode: self-restart`), the §3 `revoked` state row, and NFR-21's
  "including the self-restart after revocation" clause to describe the in-process
  reset. No code change.
- **(b) Code follows spec** — exit after teardown and let `Restart=always` in
  `face-guard.service` bring the process back. Costs a camera/SDK
  re-initialisation on every revocation and needs the watchdog path checked.

**Recommendation: (a).** The in-process reset already satisfies the *intent*
(fail-secure, technician can re-provision without a power cycle) and avoids a
restart loop if a revoked device is left powered on.

**Files.** (a) `docs/SOFTWARE_REQUIREMENTS.md` only.
(b) `provisioning/binding.py` `_handle_revoked()`, `gui_web/web_window.py`
`_on_device_revoked()`, `face-guard.service`.

**Accept.** SRS [D21](SOFTWARE_REQUIREMENTS.md#d21) closes with no residual
mismatch between FR-HB-10 and the code.

---

### Phase B — Mode plumbing and data shape

#### <a id="t4"></a>T4. `device_mode` plumbing (server half) — **DONE (B9, 2026-09-06)**

**Scope narrowed at implementation.** `face_policy` and
`DIRECTION_SELECT_TIMEOUT_SEC` were **dropped from T4** and moved to
[T8](#t8): both are `time_registry`-only parameters, and `time_registry` is
itself unimplemented and blocked at boot by [T8a](#t8a). Adding config knobs no
code reads would be dead weight. T4 therefore covers `device_mode` only.

**Was already done (rev 1.5).** `config.DEVICE_MODE` selects all four modes and
callers use `config.mode_uses_card_reader()` / `config.mode_uses_tap_to_wake()`.

**Done.**
- `config.py`: validation moved out of import-time into
  `set_device_mode(mode, source)` — the single assignment point, so a
  server-supplied value cannot bypass the `DEVICE_MODES` / `time_registry`
  checks the way a plain re-assignment would. The module-level default is
  routed through it. Added `mode_is_card_only()`.
- Server: `device_mode TEXT` on `tokens` and `devices`; `device_mode` on
  `GenerateQRRequest` (a `DeviceMode` `Literal` **excluding `time_registry`**,
  default `card_and_face`, so a bad mode is a 422 before it reaches the DB),
  `RegisterResponse` and `DeviceSummary`; persisted in `generate_qr()` and
  copied token-row → devices-row in `register_device()`, which falls back to
  `card_and_face` for tokens minted before the column existed.
- Device: `DeviceIdentity.device_mode`, populated in `provisioning/client.py`;
  `main_web.py` `_apply_provisioned_mode()` applies it **before** device
  discovery and card-reader init (the mode decides whether a reader is built at
  all); `session/controller.py` now calls `config.mode_is_card_only()` instead
  of reading `DEVICE_MODE` directly (closes the FR-MODE-03 consistency nit).
- `provisioning/binding.py` reports *"Restart for `<mode>`"* when a re-bind
  changes the mode.

**Deliberately not in the signed QR payload.** The mode travels in the
registration *response*, authenticated by the one-time provisioning token —
same trust level as `device_token`. Keeping it out of the QR avoids touching
`signing.py` / `qr_scanner.py` and holds the QR at version 17, which the device
camera can still read.

**Resolution order.** Identity value → `config.py` fallback. A missing,
corrupt or malformed identity, or one without the field (an older bound
device), all fall back with a log line; an *invalid* mode string logs an error
and keeps the fallback rather than blocking the door; `time_registry` is the
one case that deliberately refuses to boot, since falling back would silently
open the door for an attendance-only terminal.

**Applied once at boot.** Per the stakeholder ruling
([A8](SOFTWARE_REQUIREMENTS.md#a8)) a device keeps the mode it was bound with;
changing it means revoke + re-bind + restart. No mid-run reader re-init.

**Files.** `config.py`, `main_web.py`, `session/controller.py`,
`provisioning/identity.py`, `provisioning/client.py`, `provisioning/binding.py`,
`server/db.py`, `server/models.py`, `server/main.py`,
`server/tests/test_provisioning.py`, `server/tests/conftest.py`.

**Accept.** ✅ Round-trip covered by `server/tests/test_provisioning.py`
(all three modes reach the device *and* the dashboard; unknown and
`time_registry` modes rejected 422; mode absent from the signed payload;
default applies when the QR omits it). Identity round-trip and tolerance of an
older file without the field already covered by
`test_load_tolerates_unknown_fields`
([FR-DATA-04](SOFTWARE_REQUIREMENTS.md#fr-data-04)).

**Fixed en route (test isolation).** `server/tests/conftest.py` redirected
`DB_PATH` to a temp dir but not `USER_STORE_FILE`, so every server test run
rewrote the live `server/server_user_database.json` (1320 user entries).
Now redirected to the same temp dir.

---

#### <a id="t3b"></a>T3b. `faceprints` as a list — **DEFERRED (2026-09-06)**

> **Deferred by stakeholder ruling** ([SRS A7](SOFTWARE_REQUIREMENTS.md#a7)).
> **Every enrolled user carries a faceprint in every mode.** `card_only` is a
> property of a *door*, not of a *person*: site personnel are enrolled once and
> are the same people at every door, so a `card_only` terminal holds ordinary
> face-carrying records and simply never runs the face step. The face-less user
> this task was urgent for **does not exist**, so there is no sync-drop bug and
> no `card_only` breakage. The single-dict schema stays as-is.
>
> **What remains open** (tracked as [D9](SOFTWARE_REQUIREMENTS.md#d9), now
> *Accepted for now*): a dict holds exactly **one** face, so a user cannot be
> enrolled a second time — with glasses, after a beard change, under different
> lighting. That is a re-enrolment convenience, not a correctness or mode
> defect, and it is deferred until it is felt operationally.

**Original scope, if resumed.** [SRS §9.1](SOFTWARE_REQUIREMENTS.md#91-local-user-record)
specifies `faceprints` as a list; the code stores and validates a single dict.
Accept a list at sync (validating each entry) and iterate a user's faceprints
when matching.

**Files.** `db/remote_provider.py` (`_is_valid_faceprints()`, `_add_if_valid()`);
`face_auth/auth_service.py` (`_to_rsid_faceprints()` and both match loops);
`server/default_user_database.json`; `user_database_local_dev.json`;
`db/test_remote_sync.py`.

**Accept.** A record with two faceprints matches on either; a legacy
single-dict record is coerced, never crashed on. *(Note: per A7 there is no
"empty list" acceptance case — an empty list would be a data fault.)*

---

#### <a id="t7"></a>T7. `card_only` mode — ✅ **DONE**

In `card_only`, a card present and `active` in the local DB opens the relay
immediately — no session, no preview, no biometric call. Path:
`CardReader → SessionController → AccessOutput`, via
`controller._handle_card_only()` / `_run_card_only_output()` /
`_on_card_only_complete()`, with a `_card_only_busy` flag holding the reader off
for the result hold. A failed pulse yields `access_output_failed`, never a grant.

**Files.** `session/controller.py`; `config.py`.

**Accept.** With `card_only`, a valid card opens the door with the camera never
powered; an unknown card is still rejected pre-camera
([BR-02](SOFTWARE_REQUIREMENTS.md#br-02)); `card_and_face` is unaffected.
Covered off-device by `session/tests/test_card_only.py`.

---

#### <a id="t9"></a>T9. Session edge cases and the unavailable screen — ✅ **DONE (B10, 2026-09-16)** *(item 1 split to [T9a](#t9a))*

**Do.** Three corrections, all in the controller except the new screen. *(A
fourth — different-card pre-emption — was carved out as [T9a](#t9a) and is
**not** part of B10.)*

2. `on_card_detected()` must respect the init-mode guard that
   `on_user_tapped()` and `on_card_rejected()` already apply. Scope is the
   `card_and_face` branch only — the `card_only` branch already guards.
3. Apply the 20 s biometric backoff on the **card** path
   (`authenticate_with_card_and_face()`), not just the face-only path.
4. Surface that condition as a distinct "temporarily unavailable" screen. **The
   seam already exists**: `SessionView.show_unavailable()` is declared and
   aliased to `show_failure` in `WebSessionView` pending this task — so the work
   is a real `demo_ui` screen plus a controller call, not new plumbing.

**Files.** `session/controller.py`; `face_auth/auth_service.py` (backoff gate on
the card path); `demo_ui/` (new screen); `gui_web/web_window.py`
(`WebSessionView.show_unavailable()` — drop the alias).

**Accept.** A card tap during backoff shows the unavailable screen — visually
distinct from a mismatch — and never opens the door; no session can start during
init mode. *(The card-B-during-card-A clause moved to [T9a](#t9a).)*

**Delivered.** Init-mode guard on `on_card_detected()`; the FR-FACE-06 backoff
gate on `authenticate_with_card_and_face()` plus `AuthService.biometric_unavailable()`;
the slate unavailable screen end-to-end (`demo_ui/app.js` render case, CSS
tokens, `DeviceUI.unavailable()`, alias dropped). Tests:
`face_auth/tests/test_backoff_gate.py` (4), `test_init_mode_card_does_not_start_session`,
`test_init_mode_card_does_not_actuate`,
`test_card_during_biometric_backoff_shows_unavailable_not_failure`,
`test_card_mismatch_still_shows_failure_when_device_healthy`.

---

#### <a id="t9a"></a>T9a. Different-card pre-emption — **DEFERRED (2026-09-16)**

> **Deferred by stakeholder ruling.** Implemented and reviewed during B10, then
> withdrawn: the change is large relative to its value and the current behaviour
> is not a safety defect — a swallowed tap is a retry, never an unintended
> unlock. Kept as a nice-to-have, **out of scope for B10**.

**Do.** A *different* valid card during a result hold pre-empts it and starts a
new session; the cooldown stays a per-card debounce, not a global input lock
([BR-04](SOFTWARE_REQUIREMENTS.md#br-04)). Requires releasing the card flag when
the decision is known rather than when the hold expires, **and** tearing down the
in-flight hold — `start_session()` returns early while `_session_active` is set,
so releasing the flag alone is not sufficient.

**Files.** `session/controller.py` (result-hold lifecycle); `session/tests/test_controller.py`.

**Accept.** Card B during card A's failure hold starts a session for B; the same
card within 2 s is still ignored; the pre-empted session never pulses the relay.

**Note.** The per-card 2 s debounce in `auth_service.py` `start_card_monitoring()`
is checked *before* and independently of the `_card_auth_in_progress` gate, so
releasing the session flag early does not weaken it. `test_second_card_ignored_while_session_active`
currently locks in the **old** behaviour and must be rewritten when this lands.

---

### Phase C — Attendance

#### <a id="t5b"></a>T5b. Durable event queue — **now the blocker for FR-MODE-10**

**Why now.** [T8](#t8) shipped attendance on the **in-memory** ring by agreed
scope, so a check-in is lost on a power-cut and evictable under a long outage.
Attendance is live in the product but not yet durable; this task closes that.

**Do.** Add an on-disk queue for durable events; attendance uses it, telemetry
keeps the bounded ring ([FR-MODE-10](SOFTWARE_REQUIREMENTS.md#fr-mode-10): losing
a check-in is a payroll error, not a lost telemetry line). Ack-by-`event_id` is
already in place from T5a, so the queue plugs into an interface that cannot drop
undelivered entries.

**Files.** new `observability/durable_queue.py`; `observability/events.py`;
`provisioning/heartbeat.py`; `session/controller.py` (`_handle_time_registry()`
routes its emit to the durable path).

**Accept.** Attendance events survive a process kill and are delivered after
restart; telemetry stays capped at 200 drop-oldest; events emitted *during* an
in-flight heartbeat are still never acked.

---

#### <a id="t8"></a>T8. `time_registry` mode (device half) — ✅ **DONE (B13, 2026-09-30)**

**Delivered.** The user picks IN or OUT on the idle screen, taps a card, and an
`attendance_event` is journalled. The relay is never actuated.

- `config.py` — the [T8a](#t8a) `NotImplementedError` boot guard is **deleted**;
  `mode_is_time_registry()` is the branch predicate.
- `observability/events.py` — `ATTENDANCE_EVENT = "attendance_event"`.
- `session/controller.py` — `_direction` (default `"in"`), a `direction`
  property, `set_direction()` (unknown values logged and ignored) and
  `_handle_time_registry()`, routed from `on_card_detected()`. Same shape as
  `_handle_card_only()`: no session, no preview, no biometric call — and **no
  relay**.
- `gui_web/web_window.py` — `Bridge.direction_changed` Signal +
  `directionChanged(str)` Slot, `DeviceUI.set_attendance_enabled()`,
  `show_idle()` enables the toggle in this mode only, the signal is connected to
  `controller.set_direction`, and `relay=None` is passed to the controller when
  the mode is `time_registry`.
- `demo_ui/app.js` — the IN/OUT toggle pushes to `pyBridge.directionChanged(...)`.
- `server/models.py` + `server/templates/new.html` — `time_registry` added to the
  `DeviceMode` literal, the **Add a device** radio group and `MODE_LABELS`.

**Direction is Python-owned.** `runJavaScript()` is asynchronous, so the toggle
state cannot be read at card-tap time. JS therefore *pushes* every change over
the bridge and the controller keeps its own synchronous copy — the value is
already in Python when the card arrives.

**Relay blocked at two levels.** The handler never calls it, *and* the view
adapter passes `relay=None`. `test_card_records_attendance_without_relay_or_camera`
attaches a live `FakeRelay` and asserts `relay.pulses == 0`.

**Accept.** ✅ Selecting IN then tapping a registered card records exactly one
attendance event with the right direction and no relay pulse; an unregistered
card records nothing; the direction survives consecutive taps. Covered by
`session/tests/test_time_registry.py` (10 cases) plus the extended
provisioning round-trip in `server/tests/test_provisioning.py`
(`test_generate_qr_accepts_time_registry`, all four modes parametrised).
**Green gate: 157 tests.**

**Carved out, still open.**
- **[T8b](#t8b)** — `face_policy` and `DIRECTION_SELECT_TIMEOUT_SEC`. The build
  implements the `none` policy only and the direction is **sticky** rather than
  latched-with-timeout. Recorded as [D22](SOFTWARE_REQUIREMENTS.md#d22).
- **[T5b](#t5b)** — durability. Attendance currently rides the in-memory
  bounded `deque`, so records are lost on a power-cut and evictable under a long
  outage. This was the agreed scope for B13; **[FR-MODE-10](SOFTWARE_REQUIREMENTS.md#fr-mode-10)
  is not met until T5b lands.**
- **[T8s](#t8s)** — the server journal ([FR-API-15](SOFTWARE_REQUIREMENTS.md#fr-api-15)).

---

#### <a id="t8b"></a>T8b. Time-registry face policy and selection timeout

**Do.** Add the two `time_registry`-only parameters deferred out of T4 and then
out of T8. `FACE_POLICY` (`none` | `verify`): under `verify`, a card tap starts a
normal 1:1 session and only a match records the event. `DIRECTION_SELECT_TIMEOUT_SEC`
(15 s): the direction latches on press and reverts to the idle screen with
nothing recorded when the window elapses, replacing today's sticky selection.
Provision both per door alongside `device_mode`.

**Files.** `config.py`; `session/controller.py`; `gui_web/web_window.py`;
`demo_ui/app.js`; `provisioning/identity.py`, `provisioning/client.py`;
`server/models.py`, `server/main.py`, `server/db.py`.

**Accept.** Under `verify` a mismatch records nothing; a selection left idle past
the timeout returns to the IN/OUT screen recording nothing. Closes
[D22](SOFTWARE_REQUIREMENTS.md#d22).

---

#### <a id="t8s"></a>T8s. Attendance intake and journal (server half)

**Do.** Persist `attendance_event` rows distinctly rather than only as generic
telemetry, and expose a per-end-user working-hours journal
([FR-API-15](SOFTWARE_REQUIREMENTS.md#fr-api-15),
[FR-MODE-11](SOFTWARE_REQUIREMENTS.md#fr-mode-11)). Dedup by `event_id` as
everywhere else.

**Files.** `server/main.py` (`_ingest_events()`), `server/db.py`,
`server/models.py`, `server/tests/`.

**Accept.** An IN and an OUT from a device appear once each in the journal for
the right `user_id`; a replayed beat does not double-count.

---

### Phase D — Isolated fixes (no refactoring)

#### <a id="t8a"></a>T8a. Fail loud on `time_registry` until T8 lands — ➖ **RETIRED (B13)**

> **No longer applicable.** The guard existed only to stop an unimplemented mode
> from silently running as `card_and_face`. [T8](#t8) implemented the mode, so
> the `NotImplementedError` was **deleted from `config.py`** as its first step
> and `time_registry` is now a selectable, bootable mode. Kept here as an audit
> trail; nothing to do.

**Why it existed.** `time_registry` passed `DEVICE_MODES` validation but nothing
branched on it, so a terminal configured for attendance pulsed the door and
recorded nothing. A misconfiguration that opens a door is worse than a boot
failure.

**Files.** `config.py`.

---

#### <a id="t13"></a>T13. HTTP error classification
Distinguish connect error / timeout / permanent 4xx / transient 5xx in
`provisioning/client.py` (`register()`, `post_status()`) and
`db/remote_provider.py` (`load_all()`); only transient classes back off.
**Accept.** A 400 and a 503 are logged and retried differently; 410 keeps its
dedicated `DeviceRevokedError` path.

#### <a id="t14"></a>T14. Server rebinding and real door scoping
`register_device()` must **replace** the prior device row rather than minting a
second `uuid4`; stop seeding every device from `load_default_template()` — scope
users to the door.
**Accept.** Rebinding the same physical terminal leaves exactly one active row;
a new device starts with the users of *its* door, not a template.

#### <a id="t15"></a>T15. Network profile defaults and password handling — ✅ **DONE** *(see [Delivered](#delivered))*
Shipped `APPLY_NETWORK_PROFILE = False`; `network.apply()` sets the Wi-Fi
passphrase via `nmcli connection edit` on stdin (`_store_psk()`) with
`psk-flags 0` instead of passing it on the `nmcli` argv, and verifies
persistence (`_psk_is_stored()`), raising `NetworkApplyError` if the secret
didn't stick. Joining as a non-root service also needs
`deploy/50-faceguard-nm.rules` (polkit); see `docs/TERMINAL_BRINGUP.md` §4.3.
**Accept.** A dev machine is never reconfigured by default; the password is
absent from the process list; the connection is system-owned so it survives
reboot/reauth.

#### <a id="t18"></a>T18. Retire the keypad demo path — ✅ **DONE (rev 1.5)** *(see [Delivered](#delivered))*
Removed outright rather than flag-gated: the `#keypad` markup and dev-panel
button (`demo_ui/index.html`), all `.keypad__*` / `.code-*` rules
(`demo_ui/styles.css`), the keypad state machine, `expectedCode` and the
`codeEntry`/`codeApproved`/`codeRejected`/`setExpectedCode` API
(`demo_ui/app.js`), the `Bridge.codeSubmitted()` slot plus the `DeviceUI`
code_* wrappers and the `onSubmitCode` bridge wiring (`gui_web/web_window.py`),
and the code-flow documentation (`demo_ui/README.md`).
**Accept.** No credential constant ships in production assets; no code path
grants on PIN entry.

---

### <a id="delivered"></a>2.1 Delivered

Full write-ups are in git history; these are the load-bearing summaries. Every
item is **implemented and awaiting (or covered by) device validation** —
see [§3](#3-batches-and-device-validation).

| # | Task | Outcome |
|---|---|---|
| 1 | **T1** Extract `SessionController` | Session machine moved to `session/controller.py` behind `SessionView` / `Scheduler`; `web_window.py` reduced to a view adapter. Satisfies NFR-19; covered by `session/tests/` with a manual-clock scheduler. *(B1)* |
| 2 | **T1b** `gui_qt` freeze notice | Delivered 2026-08-26 as a comment-only banner, then **superseded**: `gui_qt/` and `main_qt.py` were deleted outright on 2026-08-31, so the artefact no longer exists. Nothing to maintain. |
| 3 | **T2** Decision ↔ actuation split | See the [downstream contract](#119-architecture-baseline-as-delivered) — `access_granted` is post-pulse; `relay_api.open_door()` returns `bool`; `access_output_failed` is the fail-secure outcome. *(B3)* |
| 4 | **T3** User-record schema v2 | `{user_id, name, active, permission_level, faceprints}`; `active` enforced on both auth paths; every emit rewritten to `user_id` via `AuthService.last_user_id`. `faceprints`-as-a-list carved out as [T3b](#t3b). *(B6)* |
| 5 | **T5a** Ack by `event_id` | `events.ack(event_ids)` removes by id, never by position, so a ring eviction during an in-flight beat cannot drop undelivered events. *(B4)* |
| 6 | **T6** Fail-secure revocation | On 410: emit + flush `device_revoked` **while still bound** → stop heartbeat/sync → delete identity → purge user DB incl. faceprints → in-process init-mode reset. Server-authoritative lifecycle below. **Step 6 diverges from the SRS** → [T20](#t20). *(B5)* |
| 7 | **T10** Identity file `0600` | Temp file created `0o600` via `os.open`; mode re-asserted after `os.replace`. *(B0)* |
| 8 | **T11** Validate QR `command` | `EXPECTED_COMMAND` check in `_verify()`, warning-level per FR-PROV-05. *(B0)* |
| 9 | **T12** Log score and threshold | One decision line per path carrying `sdk_success`, `score`, `threshold` and the verdict. *(B0)* |
| 10 | **T16** Init mode on every start | `start_init_mode()` always enters and emits `init_mode_entered`; an unpaired device stays in init mode until paired and a paired one scans for `INIT_MODE_DURATION_SEC` (`INIT_MODE_ENABLED` was removed; 0-length = enter-then-end, `end_init_mode()` idempotent). *(B2)* |
| 11 | **T17** systemd unit | `face-guard.service` runs `main_web.py`, `Restart=always`, with the `rpi_py_build_lib` `LD_LIBRARY_PATH` that the old unit lacked; dead `docs/rsid-host-mode.service` deleted. *(2026-08-31)* |
| 12 | **Fix** Remote DB sync re-armed on bind (FR-DB-07) | Detail below. |
| 13 | **T7** `card_only` mode | `controller._handle_card_only()` pulses the relay straight from a valid, `active` card — no session, no preview, no biometric call; `_card_only_busy` holds the reader off for the result hold; a failed pulse emits `access_output_failed`. Closes SRS [D2](SOFTWARE_REQUIREMENTS.md#d2); covered by `session/tests/test_card_only.py`. |
| 14 | **T18** Keypad/PIN path retired | Removed outright across `demo_ui/` (markup, styles, JS state machine, `deviceUI.code*` API) and `gui_web/web_window.py` (`Bridge.codeSubmitted()`, `DeviceUI.code_*`, `onSubmitCode`), taking the hardcoded `"1234"` with it. Closes SRS [D6](SOFTWARE_REQUIREMENTS.md#d6). *(rev 1.5)* |
| 15 | **`face_only` promotion** | Fourth first-class `DEVICE_MODE`; `DEMO_FACE_ONLY` / `REQUIRE_CARD_TO_START_SESSION` deleted, `DEVICE_MODES` validated at import, `mode_uses_card_reader()` / `mode_uses_tap_to_wake()` derived. No new session logic — `on_user_tapped()` → `start_session()` → `authenticate_face_only()` already existed. Device half of [T4](#t4). *(rev 1.5)* |
| 16 | **T19** Device nonce set removed | `_seen_nonces` and its rejection branch deleted from `QRScanner.__init__()` / `_verify()`; docstring no longer lists "replayed nonce" as a SECURITY rejection. Replay protection is server-side on the single-use token ([FR-API-07](SOFTWARE_REQUIREMENTS.md#fr-api-07)); `nonce` still parsed and forwarded. Closes SRS [D12](SOFTWARE_REQUIREMENTS.md#d12). *(B7)* |
| 17 | **T20** D21 ruled — spec follows code | Revocation's **in-process** return to `init_mode` is now the specified behaviour: SRS rev 1.6 reworded FR-HB-10 step 6, the §3 state diagram (`Revoked --> InitMode: in-process reset`), the `revoked` state row and NFR-21. **No code change.** Rationale: deny-all is already satisfied without a restart, and a revoked device left powered on cannot enter a restart loop. Closes SRS [D21](SOFTWARE_REQUIREMENTS.md#d21). *(B7)* |
| 18 | **T8a** `time_registry` fails loud — **since retired** | `config.py` raised `NotImplementedError` for the then-unimplemented mode, which previously passed validation and silently ran as `card_and_face` — pulsing the door and journalling nothing. The guard was **deleted** as step 1 of [T8](#t8); the artefact no longer exists. *(B7, retired B13)* |
| 19 | **T15** Network profile defaults + password handling | `config.APPLY_NETWORK_PROFILE = False` by default; `network.apply()` creates the wifi connection without inline PSK, sets the passphrase via `nmcli connection edit` fed on stdin (`_store_psk()` — never a direct keyfile write, which is root-only and breaks under the service), sets `wifi-sec.psk-flags 0` + `connection.autoconnect yes`, and verifies persistence (`_psk_is_stored()`), raising `NetworkApplyError` if the secret didn't stick system-owned. Password never touches the `nmcli` argv/process list; the profile survives reboot/reauth without a secret agent. Non-root joining needs `deploy/50-faceguard-nm.rules` (polkit, see `docs/TERMINAL_BRINGUP.md` §4.3). Closes SRS [D17](SOFTWARE_REQUIREMENTS.md#d17). `server/tests/conftest.py` pins `APPLY_NETWORK_PROFILE = False` so the suite never touches host networking. |
| 20 | **T8** `time_registry` device half | IN/OUT toggle made functional end-to-end: JS pushes each press over `Bridge.directionChanged()` (a `runJavaScript()` read is async and therefore useless at card-tap time), `SessionController` keeps a synchronous `_direction`, and `_handle_time_registry()` emits `attendance_event {user_id, direction, ts}` with **no session, no camera and no relay** — the relay is blocked both by the handler and by `relay=None` from the view adapter. Retires [T8a](#t8a) (guard deleted) and adds `time_registry` to the dashboard selector. Durability ([T5b](#t5b)), `face_policy`/timeout ([T8b](#t8b)) and the server journal ([T8s](#t8s)) remain open. Closes SRS [D3](SOFTWARE_REQUIREMENTS.md#d3) for FR-MODE-06..09. *(B13)* |

**T6 — server-authoritative revocation lifecycle** *(kept in full: T14 and T20
both depend on it).* Revocation is a server-side tombstone handshake, so the
device's local cleanup never needs to be guaranteed:

1. Operator removes the device → its row flips `active` → `suspended`
   (`server/main.py` `delete_device()`, soft delete — the row is kept as a
   tombstone). From that instant the device is untrusted: `post_status()` refuses
   every heartbeat from a `suspended` / `revoked_ack` row and always answers 410.
2. The device's next heartbeat is answered 410; the row flips to `revoked_ack`
   and the device runs its local teardown.
3. The tombstone is purged on the next device-list load (`_purge_acknowledged()`).

Because the server is the sole authority, a comms failure or a failed local DB
wipe cannot leave the device trusted: if it never sees the 410 it stays locked out
server-side, and `_handle_revoked()` destroys the identity even if the DB wipe
throws. Re-enrollment is collision-free by construction — every bind mints a fresh
`device_id` and token. **No separate revoke-ack endpoint is needed.**

**Fix — remote DB sync not re-armed after runtime binding (FR-DB-07).** A device
that booted **unbound** and then bound via QR never fetched its remote user DB,
leaving a bound `remote`-mode device with no source of truth for door access:
`AuthService.__init__` decided remote-vs-local once at boot, and QR binding
saved the identity without re-arming the provider. Fixed by
`UserDatabase.attach_remote()` / `is_remote_enabled()` (wire a provider *after*
construction) plus `AuthService.enable_remote_sync()` (load the fresh
identity, attach, do one **immediate blocking** `sync_from_remote()` so users
appear right after pairing, then start auto-sync), called off the UI thread from
`GUIWeb._on_binding_result()`. Covered by `db/test_remote_sync.py`.

---

## 3. Batches and device validation

Delivery model: each batch is a small, independently revertable change set. After
every batch the owner validates on the real device using the checklist below; the
next batch starts only after sign-off.

**Green gate.** After every batch these suites must stay green (counts verified
by collection on 2026-09-30, **157 tests total**):

| Suite | Tests |
|---|---|
| `server/tests/` | 77 |
| `session/tests/` (`test_controller.py` + `test_card_only.py` + `test_time_registry.py`) | 51 |
| `gui_web/`, `face_auth/tests/`, `db/`, `observability/`, `provisioning/tests/` | 29 |

`server/tests/conftest.py` pins `APPLY_NETWORK_PROFILE = False` for the whole
test run, so the suite never touches host networking — but note the in-tree
default has **drifted back to `True`** ([FR-NET-03](#110-network-profile--fr-net),
[D17](SOFTWARE_REQUIREMENTS.md#d17)) and should be restored. The reference
environment is the project venv — **`.venv/`** in the repo root (rev 1.3 said
`.env`, which does not exist); invoke as `.venv/bin/python -m pytest`. `pytest`
is not on the system Python of every dev box.

| Batch | Content | Status |
|---|---|---|
| **B0** | [T10](#delivered) + [T11](#delivered) + [T12](#delivered) | Implemented — awaiting device validation |
| **B1** | [T1](#delivered)a: `session/controller.py`, web UI ported | Implemented — awaiting device validation |
| **B2** | [T1b](#delivered) freeze notice *(since superseded by the `gui_qt/` deletion)* + [T16](#delivered) | Implemented — awaiting device validation |
| **B3** | [T2](#delivered) decision separation | Implemented — awaiting device validation |
| **B4** | [T5a](#delivered) ack-by-`event_id` | Implemented — awaiting device validation |
| **B5** | [T6](#delivered) fail-secure revocation | Implemented — awaiting device validation |
| **B6** | [T3](#delivered) schema v2 (server, then device) | Implemented — awaiting device validation |
| **B7** | [T19](#t19) nonce removal + [T20](#t20) D21 ruling + [T8a](#t8a) `time_registry` guard | Implemented 2026-09-06 — awaiting device validation |
| ~~B8~~ | ~~[T3b](#t3b) `faceprints` as a list~~ | **cancelled 2026-09-06** — deferred by [A7](SOFTWARE_REQUIREMENTS.md#a7); [B9](#t4) is the next batch |
| B9 | [T4](#t4) `device_mode` server plumbing | **Implemented 2026-09-06** — awaiting device validation |
| B10 | [T9](#t9) init-mode guard + card-path backoff + unavailable screen | **Implemented 2026-09-16** — awaiting device validation. Pre-emption split out as [T9a](#t9a) and **deferred** |
| B11 | [T5b](#t5b) durable event queue | pending — now also carries [FR-MODE-10](SOFTWARE_REQUIREMENTS.md#fr-mode-10) for the **shipped** attendance flow |
| B12 | [T8s](#t8s) server half (attendance intake + journal) | pending |
| B13 | [T8](#t8) device half (IN/OUT flow) | **Implemented 2026-09-30** — awaiting device validation. `face_policy` / `DIRECTION_SELECT_TIMEOUT_SEC` split out as [T8b](#t8b); durability stays with [T5b](#t5b) |
| B14 | [T13](#t13) + [T14](#t14) + restore the [T15](#t15) `APPLY_NETWORK_PROFILE` default | pending |
| B15 | [T8b](#t8b) face policy + selection timeout | pending |

### B0 device checklist

1. **T10** — provision (or re-provision) the terminal, then
   `ls -l device_identity.json` → must show `-rw-------`.
2. **T11** — scan a QR with a non-`provision_device` command → rejected with
   `QR rejected (unsupported command …)` at WARNING; a normal QR still binds. To
   mint a wrong-command QR use `other/qr_code_poc/gen_qr_code.py` with the command
   edited, or skip (covered off-device by automated tests).
3. **T12** — one grant and one deny → the log shows
   `1:1 decision: card=… sdk_success=… score=… threshold=400 -> GRANT` and
   `… -> DENY`.

### B1 device checklist

The session machine moved to `session/controller.py` (pure Python — no Qt or
`rsid_py`) with `web_window.py` reduced to view/scheduler adapters. Confirm the
ported web UI is behaviourally unchanged:

1. **Grant** — tap a registered card with the matching face → camera view, then
   "Welcome, `<name>`", then automatic return to idle. Log shows the unchanged
   `1:1 decision: … -> GRANT` line.
2. **Card mismatch** — registered card, wrong/absent face → one brief failure
   screen, then idle; no retry loop, no relay pulse.
3. **Unregistered card** — unknown card → brief failure only, with **no** camera
   preview or auth attempt.
4. **Session timeout / face-only mode** — with `DEVICE_MODE = "face_only"`, a tap starts
   a face-only session that retries on cadence and falls back to idle after
   `AUTH_SESSION_TIMEOUT_SEC`.
5. **Init mode + provisioning** — "Init Mode" overlay + camera; a valid QR binds
   once and scanning stops; the overlay times out back to idle.

### B2 device checklist

Init mode is the entry state on **every** start (T16). An unpaired device stays in it
until a QR pairs it; a paired one scans for `INIT_MODE_DURATION_SEC`.

1. **Already-bound terminal still scans** — boot a bound device → overlay +
   camera at startup; a valid QR re-provisions without a factory reset.
2. **Window timeout** — nothing presented → overlay times out after
   `INIT_MODE_DURATION_SEC`, UI returns to idle.
3. **Zero-length window** — `INIT_MODE_DURATION_SEC=0` → no lingering overlay or
   preview, straight to idle, and `init_mode_entered` still emitted (single path).
4. **Unpaired device waits** — boot with no `device_identity.json` → stays in
   init mode past the window until a QR pairs it.

*(The rev 1.1 item "`gui_qt` unchanged" is dropped — the directory no longer
exists.)*

### B3 device checklist

Decision (recognition) is separated from actuation (T2). With `RUN_WITH_RELAY=True`
and a strike wired:

1. **Grant opens the door before "Welcome"** — the strike pulses, *then* the
   welcome screen. Event order `auth_matched` → `relay_opened` → `access_granted`,
   never `access_granted` first.
2. **Relay failure fails secure** — strike disconnected/faulted → a **failure**
   screen, an `access_output_failed` event, and **no** `access_granted`.
3. **Denial never pulses** — wrong/absent face → failure screen, `access_denied`,
   no `relay_opened`.
4. **Relay-off demo still grants** — `RUN_WITH_RELAY=False` → "Welcome" and
   `access_granted` with no physical pulse.

### B4 device checklist

Acknowledgement is by `event_id`, not position (FR-HB-05). Bound to a reachable
server:

1. **Events deliver end-to-end** — a grant, a denial and a QR rejection each
   appear exactly once server-side after the next beat.
2. **Nothing lost under load** — a burst of rapid taps so several ride one beat;
   every one lands and the pending buffer drains to 0.
3. **Failed beat keeps events** — block the server mid-beat; events stay buffered
   and go out on the next successful beat.
4. **Shutdown flush** — stop the app with pending events; the final flush
   delivers them and acks by id.

### B5 device checklist

Fail-secure revocation (T6). With the device bound and online:

1. **Revoke from the dashboard** → on the next heartbeat the device logs the 410,
   and the server shows `device_revoked` **received** (flushed while the
   credential was still valid).
2. **Local wipe** — `device_identity.json` is gone and the user DB file is empty
   on disk.
3. **Deny-all** — a previously working card tap is refused; no relay pulse.
4. **Re-provision without a power cycle** — present a fresh QR → the device binds,
   syncs its users immediately (FR-DB-07 fix) and grants again.
5. **Note for [T20](#t20)** — confirm whether the process stayed up (in-process
   reset, current behaviour) or restarted; this is the observation that settles
   D21.

### B6 device checklist

User-record schema v2 (T3).

1. **Round trip** — a server-side user with `user_id` syncs and grants normally.
2. **`active: false` denies** — suspend a user server-side, re-sync → the card tap
   is refused with `access_denied` / `reason="user_inactive"`, no relay pulse.
3. **Malformed record skipped** — a record without `user_id` is skipped and
   counted (`db_sync_invalid_record` / `db_sync_skipped_entries`), and the rest of
   the payload still applies.
4. **No PII in telemetry** — server event log shows `user_id` only: no cardholder
   name, no raw card id, including for an unregistered tap
   (`reason="card_unregistered"`).

### B7 device checklist

Nonce removal (T19), the D21 ruling (T20) and the `time_registry` guard (T8a).

1. **QR still binds** — present a valid provisioning QR in init mode → the device
   binds and syncs users as before. Log shows
   `QR schema/command/signature/expiry checks passed` (no "nonce" in that line).
2. **Replayed QR is refused by the *server*** — present the **same** QR a second
   time → it passes local verification (no `SECURITY: nonce already used` line
   any more) and registration fails with an actionable server reason.
3. **Expired / wrong-key QR still rejected locally** — unchanged behaviour.
4. **T8a guard** — set `DEVICE_MODE = "time_registry"` → the app refuses to start
   with `NotImplementedError: ... not implemented yet (T8)`. Restore
   `card_and_face` afterwards.
5. **T20 observation** — revoke the device from the dashboard and confirm the
   process **stays up** and returns to init mode in-process. This is now the
   *specified* behaviour, not a deviation.

### B9 device checklist

1. **Recreate the server DB** — `server/data/faceguard.db` gains `device_mode`
   columns on `tokens` / `devices`. `CREATE TABLE IF NOT EXISTS` will **not**
   add them to an existing file and no migration is provided: delete the file
   and let the server recreate it. *(At implementation time `server/data/` was
   empty, so nothing had to be deleted.)*
2. **Dashboard selector** — open **Add a device**: the form shows an
   **Operating mode** block with *Card + face* pre-selected, plus *Card only*
   and *Face only*. `time_registry` is deliberately absent (it is rejected
   server-side and blocked at boot by [T8a](#t8a)). Pick a mode and generate:
   the result panel echoes it in the **Mode** row.
3. **`card_and_face` (default)** — generate a QR leaving the default selected,
   bind → `device_identity.json` shows `"device_mode": "card_and_face"`; the
   device page **Mode** row shows the same. Restart: log line
   `Device mode: card_and_face (provisioned by server)`. Card tap → face step.
4. **`card_only`** — revoke, generate a QR with **Card only** selected,
   re-bind. The bind screen shows **"Restart for card_only"**. Restart → a
   registered card pulses the relay with **no camera and no session**.
5. **`face_only`** — revoke, re-bind with **Face only** selected,
   restart → **no card reader is initialised** (no `initialize_card_reader()`
   line) and a screen tap starts a 1:N session.
6. **Unbound fallback** — delete `device_identity.json`, restart → log shows
   `Device mode: card_and_face (config.py fallback)` and the device boots into
   init mode.
7. **Older identity file** — add a `device_mode`-less identity (or edit the key
   out) → boots on the `config.py` fallback, no crash. Confirms an
   already-bound device is not bricked by the upgrade.
8. **Corrupt identity** — truncate the file mid-JSON → boots on the fallback
   with `Could not read device identity for mode (ignored)`, not a traceback.
9. **Bad mode string** — hand-edit `"device_mode": "card-only"` → error logged,
   device keeps `card_and_face` and still opens the door (a typo must not
   disable the terminal).
10. **Server rejects bad modes** — `POST /devices/generate-qr` with
    `"device_mode": "time_registry"` or `"card-only"` → **422**, no token minted.

### B10 device checklist

1. **Init-mode guard** — during the startup QR window, tap a **registered** card
   → no session starts, the camera stays on the QR scan, no relay pulse. A valid
   QR still binds; after the window closes the same card works normally.
2. **Card-path backoff** — force the RealSense into its 20 s error backoff, then
   tap a registered card → the **slate "temporarily unavailable" screen** appears
   and the door stays shut. Confirm the card path fails fast on the gate (no
   second `hardware_error` burst per tap).
3. **Unavailable vs mismatch** — with the device **healthy**, present a
   non-matching face → the normal red failure screen, *not* the slate one. The
   two must be distinguishable in both directions.
4. **Backoff expiry** — wait out the 20 s window, then tap a registered card with
   a matching face → normal grant. The backoff must not latch permanently.
5. **Slate screen in a browser** — verify the unavailable screen actually renders
   (colours, copy, hold duration). It has only been checked via the Python call
   path; `node` is not installed, so the JS was never executed in a browser.
6. **Not in scope** — different-card pre-emption ([T9a](#t9a)) is deferred: a
   second card during a result hold is still swallowed. Do **not** raise it as a
   B10 defect.

### B13 device checklist

`time_registry` is now bootable and selectable in the dashboard. Provision a
spare terminal with **Time registry** and validate:

1. **Mode reaches the device** — in **Add a device**, pick *Time registry*,
   generate, bind. `device_identity.json` shows `"device_mode": "time_registry"`;
   the bind screen shows **"Restart for time_registry"**. Restart → log line
   `Device mode: time_registry (provisioned by server)`. No `NotImplementedError`
   — the [T8a](#t8a) guard is gone.
2. **IN/OUT toggle is visible and live** — the idle screen shows the Check In /
   Check Out control (it stays hidden in the other three modes). Pressing an
   option moves the highlight *and* produces a Python-side log line; the JS is no
   longer cosmetic.
3. **Attendance, no door** — press **IN**, tap a registered card → an
   `attendance_event` with `direction: "in"` and the right `user_id` reaches the
   server, a success screen shows the cardholder's name, and the strike **does
   not pulse**. Verify with a strike physically wired: this is the defining rule
   of the mode.
4. **Direction is respected and sticky** — press **OUT**, tap → `direction: "out"`.
   Tap again *without* touching the toggle → still `"out"`. The selection holds
   until the other button is pressed; there is **no** `DIRECTION_SELECT_TIMEOUT_SEC`
   revert yet ([T8b](#t8b)) — do not raise that as a defect.
5. **No camera, no session** — throughout step 3/4 the preview never starts and
   no `auth_matched` / `access_granted` / `access_denied` events appear. Face
   policy `verify` is not implemented ([T8b](#t8b)).
6. **Unregistered card** — tap an unknown card → failure screen, **zero**
   attendance events, no relay.
7. **Durability gap (expected)** — record an IN while the server is unreachable,
   then `kill -9` the process before the next heartbeat → the event **is lost**.
   This is the agreed B13 scope; [FR-MODE-10](SOFTWARE_REQUIREMENTS.md#fr-mode-10)
   lands with [T5b](#t5b)/B11. Confirm the loss is limited to attendance-in-flight
   and nothing else misbehaves on restart.
8. **Other modes unaffected** — re-bind the terminal as `card_and_face` and
   confirm a normal grant still works, with the IN/OUT control hidden.

*(Per-batch checklists for B11/B12/B14/B15 are added when each batch is implemented.)*

## 4. Installation pairing refactor

**Status:** implemented locally, 2026-10-18; deployment and physical Pi checks pending. Owner validates the
camera and deployment on Raspberry Pi 5. No production API calls are part of
planning or automated tests.

### 4.1 Agreed input and server contract

The QR contains unsigned JSON:

```json
{"installationId":"6ad4bbae041ea07eac2a9847","deviceType":"Genie Door Camera Lite","serverLink":"https://api-dev.itsu.tech"}
```

Require a JSON object with three non-empty string fields and a valid HTTP(S)
server address. Preserve the camelCase wire names. Do not require the old
schema, command, signature, expiry, nonce, provisioning token, or trust store.
Additional fields may be ignored. No network profile is present: the terminal
must already have a working network connection.

Call the QR server, off the UI thread:

```text
POST {serverLink without trailing slash}/installation/pair
Content-Type: application/json

{"installationId":"<QR installationId>","mac":"AA:BB:CC:DD:EE:FF","serial":"<hardware serial>"}
```

Pairing is public; send no Authorization header in this phase. Optional
technician authentication is outside this refactor. The supplied description
assigns HTTP 201/pending to installation creation, not necessarily pairing.
Accept a successful 2xx pairing response only when its JSON reports
`status: "paired"` and contains the required installation/hardware identifiers.
A pending response is not completed pairing.

The terminal consumes the existing pending installation; it does not create
one. It does not send `deviceType`, the old token/nonce, or app/SDK versions
in the pair request unless the API contract is later extended.

**Server scope added:** implement this contract in our `server/` application
deployed at `https://rsid-face-guard.onrender.com`. For our end-to-end test,
generate the QR with `serverLink` set to that Render URL and an installation
created on that server. The ITS URL above illustrates the supplied format;
its installation IDs cannot be assumed to exist on Render. The terminal still
uses the URL from the QR, rather than hardcoding Render in the scanner.
Pairing directly with ITS while fetching users from Render would require a
separate cross-server mapping/bootstrap contract; it is not implied by this
same-server implementation plan.

### 4.2 Identity and temporary defaults

Persist a versioned pairing identity, atomically, with explicit separate
fields. Do not coerce this response into the old token-based identity.

| New identity field | Source / rule |
|---|---|
| `installation_id` | Response `_id`; must match QR `installationId` |
| `device_id` | Response `device` (hardware record ID), distinct from `_id` |
| `server_url` | QR `serverLink`, normalized without trailing slash |
| `device_type` | Response `deviceType`; QR value retained as the requested type for diagnostics |
| `mac`, `serial` | Exact identifiers used in the pair request |
| `customer_id`, `customer_name` | `customer._id`, `customer.name` when present |
| `venue_id` | `venue` ID from response |
| `gate_id`, `gate_name` | `gate._id`, `gate.name` when present |
| `paired_at` | Local UTC time when the successful result is persisted; keep server `timeStamp` separately if useful |
| `device_mode` | Explicit temporary default: `config.DEVICE_MODE`, initially `face_only` |
| `network_profile` | Temporary default: `{"mode":"local"}`; do not call NetworkManager |
| device API token | Our Render pair response adds `device_token` for existing users/status APIs; absent in the supplied ITS response, never invented by the client |
| heartbeat interval | Our Render extension supplies `heartbeat_interval_sec`; fall back to `config.HEARTBEAT_INTERVAL_SEC` when a real token is available |
| database sync interval | Keep existing `config.DB_SYNC_INTERVAL_SEC` for the current database adapter |

The response example has a different installation ID from the QR example;
fixtures must use matching IDs for a successful test. `deviceType` is also
different (Lite versus Pro): use the paired response as authoritative metadata
and log the difference, without inferring an operating mode from the label.
`customer.serverLink` is metadata in this phase; do not silently switch the
pairing or database server to that URL.

Keep temporary defaults in one named configuration/adapter location and mark
them for replacement when the new APIs provide real values. Preserve all four
existing modes and apply the selected mode before hardware initialization.

### 4.3 Render server and current database integration

Keep our existing local JSON schema, faceprints, matching logic, remote
provider, cache and bearer-authenticated users/status endpoints. Extend our
pair response with `device_token` and `heartbeat_interval_sec` so a newly
paired device can use them immediately. These are **our compatibility
extensions**, not fields promised by the supplied ITS contract. The response
`device` value must identify the same row used by `/devices/{id}/users` and
`/devices/{id}/status`. Persist the issued token using the existing credential
handling. Do not treat the public Pi serial as an authentication secret.

Server work:

1. Add an `installations` table with installation ID, customer/site/door
   assignment (exposed as customer/venue/gate), device type, pending/paired
   status, paired device ID and timestamps. Add a nullable serial column and
   unique index for non-empty normalized serials on `devices`; keep existing
   devices valid. Use a schema migration for deployed databases, not just a
   changed `CREATE TABLE IF NOT EXISTS` statement.
2. Add an admin-protected installation creation action and endpoint, proposed
   `POST /installation`, returning 201/pending. Generate an unsigned QR with
   exactly `installationId`, `deviceType`, and `serverLink`. Set deployed
   `PUBLIC_BASE_URL=https://rsid-face-guard.onrender.com`. Update the dashboard
   Add device form, pending list and detail page for this flow. Keep operating
   mode at the temporary configured default; the new QR carries no mode or
   network profile.
3. Add public `POST /installation/pair` accepting the exact three request
   fields. Validate that the installation exists and is pending. In one
   transaction, create/reuse the hardware row by serial, bind it to the
   installation, mark paired, and issue credentials. Respond with the supplied
   nested installation shape plus our compatibility fields. Return 200/paired
   on success; define 404 for unknown installations and 409 for ownership/
   hardware conflicts. Optional technician-token support is deferred; existing
   admin authentication protects installation creation and dashboard actions.
4. Define recovery explicitly: a replay for the same installation and same
   normalized serial/MAC returns the same hardware identity; another device
   cannot claim an already paired installation. Provide a recoverable credential
   issuance policy for lost responses (proposed: rotate and return a fresh
   token on a matching replay). Concurrent calls must never create duplicate
   hardware rows. Document that token rotation invalidates the prior token.
5. A new installation for an already known serial moves that hardware record
   to the new gate, retires the previous active assignment and invalidates old
   credentials. Refresh its assigned users using the current dataset/assignment
   mechanism. Keep the existing default-template seeding as an explicit
   temporary demo behavior; true gate-scoped datasets remain T14 follow-up.
6. On device success, save identity, start an immediate current-database fetch,
   periodic sync and the existing heartbeat with the returned credentials.
   Retain current HTTP 410 revocation and local-cache behavior. A missing token
   in a non-Render response does not enable unauthenticated users/status calls;
   report that database integration is unavailable for that backend.
7. Preserve old saved identities and endpoints while migrating the client.
   Old signed QR issuance is removed from the primary dashboard path; legacy
   endpoints can remain temporarily for existing devices and tests.

Deploy server support before switching the production client. Verify Render's
database and user-store persistence settings before migration; preserve
existing records. Use a designated test installation for live verification.

### 4.4 Ordered implementation work

| Step | Change | Main files |
|---|---|---|
| P1 | Extract a shared unsigned-payload parser from the PoC; production scanner decodes frames and uses it, without crypto imports or key loading | `qr_scanner/qr_scanner.py`, new parser module, `qr_scanner/poc.py`, package exports |
| S1 | Add installation/serial migrations, API models, creation and pairing endpoints, idempotency and compatibility credentials | `server/db.py`, `server/models.py`, `server/main.py`, `server/user_store.py`, server tests |
| S2 | Update dashboard QR creation/pending/paired views and Render configuration; deploy backward-compatible server support first | `server/templates/`, `server/config.py`, `render.yaml`, server docs |
| P2 | Add versioned pairing identity with optional server-issued token, defaults and migration preserving old credentials | `provisioning/identity.py`, `config.py`, `main_web.py` |
| P3 | Read serial and MAC; implement pair request, response validation, and clear HTTP/timeout errors | `provisioning/client.py`, startup hardware metadata helper |
| P4 | Replace registration orchestration with pair → validate → save → activate database adapter; marshal results to UI | `provisioning/binding.py`, `gui_web/web_window.py`, `face_auth/auth_service.py` |
| P5 | Update controller diagnostics and completion/retry states; keep duplicate scans from launching concurrent requests | `session/controller.py`, `gui_web/web_window.py` |
| P6 | Update relevant automated tests and docs; remove obsolete device-side signing settings/dependencies only after checking remaining callers | tests, SRS, `DEVICE_SERVER_API.md`, setup docs, requirements |

Keep P2–P4 in one coherent production change so an intermediate identity shape
does not break startup or database access. S1/S2 must be available before
end-to-end client validation. Keep signing dependencies while legacy endpoints
still use them. Historical POC tools can remain isolated.

### 4.5 Hardware identifiers and state transitions

**Confirmed: `serial` is the Raspberry Pi board serial**, not the camera
serial. Read `/proc/device-tree/serial-number`, remove its trailing NUL and
whitespace, and normalize as a lowercase 16-digit hexadecimal string while
preserving leading zeros. Fall back to the `Serial` entry in `/proc/cpuinfo`.
Use the full value rather than truncating it. Reject missing, malformed or
all-zero values with a clear pairing error. Windows uses an explicit stable
`DEVICE_SERIAL_OVERRIDE`, such as `dev-win-<chosen-machine-id>`, clearly marked
as a development identifier and kept unchanged across runs. Do not derive a
replacement from the camera, COM port, hostname, or a fresh random UUID.
On Render, use the serial as the hardware lookup/deduplication key, and retain
an internal hardware ID as the API record identifier. The serial identifies a
board; it is neither a credential nor a guarantee against spoofed requests.
Official reference: [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)
documents the full Pi 5 serial at `/proc/device-tree/serial-number` and the
`Serial` entry in `/proc/cpuinfo`.
Format the existing MAC lookup as uppercase colon-separated octets and allow
an explicit development override. Keep identifiers stable across restarts.

Target UI flow:

```text
startup → QR scan window → valid unsigned payload → pairing in progress
  → paired response + identity saved → success (3 s)
    → fetch current DB / start configured refresh → idle
  → invalid response / HTTP failure / save failure → error (6 s)
    → fresh QR scan window
```

Start the immediate DB fetch on a worker after the successful save; it need
not hold the success screen open. A database fetch failure does not roll back
successful pairing. Stop QR scan timers while pairing, and allow exactly one
pair request at a time. Invalid QR content keeps the current scan window open.
An unbound terminal whose window expires must not enter access operation with
the development dataset unless explicit development mode is enabled.

On reboot, load the new identity and resume the configured database source;
do not repeat `/installation/pair`. Retain startup QR scanning for re-pairing.
On a re-pair failure, keep the prior identity and database settings intact.
On success, replace the local pairing identity only after persistence succeeds.
For our Render server, implement and test the replay/replacement semantics in
§4.3 before enabling bounded retries. For other backends, do not automatically
replay a timed-out POST without their idempotency contract. If pairing
succeeds remotely but saving fails, report that explicitly for recovery.

### 4.6 Validation and completion criteria

- Unsigned QR works through the real production frame decoder, including the
  example payload. Missing fields, non-object JSON and invalid URLs are rejected
  without stopping the scan window. No keys or cryptography are needed.
- Mocked HTTP asserts the exact pair URL/body and absence of Authorization;
  cover paired 200/201 responses, pending, mismatched installation ID, missing
  hardware ID, malformed JSON, timeout, 4xx and 5xx. Never pair a real
  installation in an automated test.
- Cover atomic-save failure, old-identity migration, restart without re-pair,
  duplicate scans, failed re-pair preserving prior state, and failure returning
  to a fresh scan window.
- Verify no old registration request is sent after scanning the new QR. Users
  and heartbeat requests go to Render with its actual issued token; a backend
  without a token receives neither call. Retain cache on sync failure and
  confirm no Wi-Fi reconfiguration occurs.
- Server tests cover fresh/migrated databases, pending creation, unsigned QR
  payload, pair/replay/conflict, concurrent pair attempts, token rotation,
  serial-based rebinding, assigned users, status and HTTP 410 revocation.
- Re-run affected session/mode tests; attendance never pulses the relay.
- Windows manual check: scan from the phone, inspect parsed fields, pair using
  a designated Render test installation, inspect saved identity, and confirm
  current remote DB fetch and heartbeat after restart without re-pairing.
- RPi5 owner check: repeat with RealSense frames, confirm stable MAC/serial,
  UI responsiveness, offline cached access after pairing, and startup under
  systemd. Record physical validation separately from Windows test results.

The serial source and database server are now settled: Raspberry Pi board
serial and our Render server. This plan assumes Render hosts pairing as well
as the current users/status APIs. Pairing against ITS with Render as a separate
database service would need an explicit bridge and separate credentials.


### 4.7 Implementation notes (2026-10-18)

- Temporary defaults: `face_only` and `{"mode":"local"}` on device and server.
  Existing saved identities retain their operating modes.
- Unsigned parsing is shared by PoC and production scanner. Device crypto and
  trust-store loading are removed; legacy server signing stays isolated.
- Additive SQLite migration adds installations and a unique nullable serial.
  Dashboard creation/status and hardware serial display are wired.
- Matching replay rotates credentials; a new installation reuses hardware by
  Pi board serial, replaces the prior assignment and seeds the demo dataset.
- Identity version 2 separates installation/hardware IDs. A successful save
  activates existing authenticated database and heartbeat services.
- Pair failure restarts scanning; concurrent bind requests are suppressed.
  Unbound devices cannot start access sessions. Windows needs a stable explicit
  `DEVICE_SERIAL_OVERRIDE=dev-...`; Pi reads the board serial automatically.
- Render settings target the named server and persistent user store. Preserve
  the existing assigned-user file before switching its path in a live deploy.
