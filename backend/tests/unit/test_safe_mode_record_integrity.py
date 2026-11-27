"""Malformed or contradictory safety files must never authorize new exposure."""
import json

import pytest

from app.services.safe_mode import NORMAL, SAFE_MODE, SafeModeService, SafeModeTrigger


@pytest.fixture(autouse=True)
def no_database_overlay(monkeypatch):
    from app.services import db
    monkeypatch.setattr(db, "storage_fault", lambda: None)


@pytest.mark.parametrize("blob", [
    None, [], 42, "NORMAL",
    {"state": NORMAL, "triggers": [SafeModeTrigger.STORAGE_UNAVAILABLE]},
    {"state": NORMAL, "triggers": "OPERATOR"},
    {"state": NORMAL, "triggers": None},
    {"state": NORMAL, "triggers": [123]},
    {"state": NORMAL, "triggers": ["UNKNOWN_TRIGGER"]},
    {"state": NORMAL, "reason": ["not a string"]},
    {"state": NORMAL, "updated_at": 0},
    {"state": NORMAL, "runtime_sha": {}},
    {"state": NORMAL, "entered_at": False},
])
def test_malformed_or_contradictory_state_fails_closed(tmp_path, blob):
    path = tmp_path / "safe.json"
    path.write_text(json.dumps(blob), encoding="utf-8")
    svc = SafeModeService(path)
    result = svc.read()
    assert result.state == SAFE_MODE
    assert SafeModeTrigger.SAFETY_STATE_UNAVAILABLE in result.triggers
    assert not svc.may_open_new_exposure()
    assert result.may_manage_existing_exposure


@pytest.mark.parametrize("raw", [b"\xff\xfe", b"{truncated", b"[" * 2000 + b"]" * 2000])
def test_unreadable_file_fails_closed(tmp_path, raw):
    path = tmp_path / "safe.json"
    path.write_bytes(raw)
    assert not SafeModeService(path).may_open_new_exposure()


def test_valid_legacy_normal_remains_compatible(tmp_path):
    path = tmp_path / "safe.json"
    path.write_text(json.dumps({"state": NORMAL}), encoding="utf-8")
    assert SafeModeService(path).may_open_new_exposure()


def test_valid_halt_preserves_known_trigger(tmp_path):
    path = tmp_path / "safe.json"
    path.write_text(json.dumps({"state": SAFE_MODE, "triggers": [
        SafeModeTrigger.STORAGE_UNAVAILABLE
    ]}), encoding="utf-8")
    result = SafeModeService(path).read()
    assert result.active
    assert result.triggers == (SafeModeTrigger.STORAGE_UNAVAILABLE,)
    assert result.may_manage_existing_exposure
