"""A bind that changes the device mode asks for a restart; an unchanged mode does not."""

from unittest import mock

import pytest

import config
from provisioning.binding import BindingManager


class _Identity:
    device_id = "dev-12345678"
    door_id = "door-1"
    device_token = "tok"

    def __init__(self, mode):
        self.device_mode = mode


def _bind(new_mode):
    mgr = BindingManager()
    results = []
    with mock.patch("provisioning.binding.client.pair", return_value=_Identity(new_mode)), \
         mock.patch("provisioning.binding.identity_store.save", return_value=True), \
         mock.patch.object(BindingManager, "_start_heartbeat"), \
         mock.patch.object(BindingManager, "_stop_heartbeat"):
        mgr._bind({}, lambda ok, msg: results.append((ok, msg)))
    return mgr, results


def test_mode_change_requests_restart(monkeypatch):
    monkeypatch.setattr(config, "DEVICE_MODE", "face_only")
    mgr, results = _bind("card_only")
    assert mgr.restart_needed is True
    assert results[0][0] is True
    assert "Restarting for card_only" in results[0][1]


@pytest.mark.parametrize("new_mode", ["face_only", None])
def test_same_or_no_mode_does_not_restart(monkeypatch, new_mode):
    monkeypatch.setattr(config, "DEVICE_MODE", "face_only")
    mgr, results = _bind(new_mode)
    assert mgr.restart_needed is False
    assert "Restarting" not in results[0][1]
