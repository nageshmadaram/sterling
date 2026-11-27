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


def test_transitions_hold_exclusive_lock_through_write(tmp_path, monkeypatch):
    import fcntl

    path = tmp_path / "safe.json"
    svc = SafeModeService(path)
    original = svc._write
    checked = []

    def write(state):
        with path.with_name(path.name + ".lock").open("rb") as contender:
            with pytest.raises(BlockingIOError):
                fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)
        checked.append(state.state)
        original(state)

    monkeypatch.setattr(svc, "_write", write)
    svc.initialise(operator_ack=True)
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    svc.release()
    assert checked == [NORMAL, SAFE_MODE, NORMAL]


def test_concurrent_engagement_preserves_all_triggers(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "safe.json"
    svc = SafeModeService(path)
    svc.initialise(operator_ack=True)
    triggers = [SafeModeTrigger.STORAGE_UNAVAILABLE,
                SafeModeTrigger.UNKNOWN_BROKER_EXPOSURE,
                SafeModeTrigger.PROTECTION_FAILURE,
                SafeModeTrigger.OPERATOR]
    barrier = Barrier(len(triggers))

    def engage(trigger):
        barrier.wait(timeout=10)
        SafeModeService(path).engage(trigger=trigger)

    with ThreadPoolExecutor(max_workers=len(triggers)) as pool:
        list(pool.map(engage, triggers))
    result = svc.read()
    assert result.active
    assert set(result.triggers) == set(triggers)
    assert not list(tmp_path.glob("*.staging"))


def test_failed_replace_keeps_previous_safety_record(tmp_path, monkeypatch):
    import os

    path = tmp_path / "safe.json"
    svc = SafeModeService(path)
    svc.engage(trigger=SafeModeTrigger.STORAGE_UNAVAILABLE)
    before = path.read_bytes()

    def fail_replace(*args):
        raise OSError("simulated rename failure")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated rename failure"):
        svc.release(operator_ack=True)
    assert path.read_bytes() == before
    assert svc.read().active
    assert not list(tmp_path.glob("*.staging"))


def test_atomic_write_syncs_file_before_directory(tmp_path, monkeypatch):
    import os
    import stat

    original = os.fsync
    syncs = []

    def observe(fd):
        mode = os.fstat(fd).st_mode
        syncs.append("directory" if stat.S_ISDIR(mode) else "file")
        original(fd)

    monkeypatch.setattr(os, "fsync", observe)
    SafeModeService(tmp_path / "safe.json").initialise(operator_ack=True)
    assert syncs == ["file", "directory"]
