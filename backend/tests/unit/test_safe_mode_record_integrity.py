"""Malformed or contradictory safety files must never authorize new exposure."""
import json

import pytest

from app.services.safe_mode import NORMAL, SAFE_MODE, SafeModeService, SafeModeTrigger


@pytest.fixture(autouse=True)
def no_database_overlay(monkeypatch):
    from app.services import db
    monkeypatch.setattr(db, "storage_fault", lambda: {})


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
    assert syncs == ["file", "directory", "file", "directory", "directory"]


@pytest.mark.parametrize("fault", [{"error": "disk unavailable"}, None, "invalid"])
def test_storage_fault_or_invalid_health_never_allows_normal(tmp_path, monkeypatch, fault):
    from app.services import db
    from app.services.safe_mode import SafeModeError

    path = tmp_path / "safe.json"
    svc = SafeModeService(path)
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    before = path.read_bytes()
    monkeypatch.setattr(db, "storage_fault", lambda: fault)

    assert svc.read().active
    assert SafeModeTrigger.STORAGE_UNAVAILABLE in svc.read().triggers
    with pytest.raises(SafeModeError, match="refusing NORMAL"):
        svc.release(operator_ack=True)
    assert path.read_bytes() == before
    missing = SafeModeService(tmp_path / "missing.json")
    with pytest.raises(SafeModeError, match="refusing NORMAL"):
        missing.initialise(operator_ack=True)
    assert not missing.path.exists()

    monkeypatch.setattr(db, "storage_fault", lambda: {})
    assert svc.read().active
    assert svc.release(operator_ack=True).state == NORMAL


def test_storage_health_exception_blocks_normal_file_and_transitions(tmp_path, monkeypatch):
    from app.services import db
    from app.services.safe_mode import SafeModeError

    svc = SafeModeService(tmp_path / "safe.json")
    svc.initialise(operator_ack=True)
    original = svc.path.read_bytes()

    def broken_probe():
        raise OSError("health authority inaccessible")

    monkeypatch.setattr(db, "storage_fault", broken_probe)
    state = svc.read()
    assert state.active
    assert SafeModeTrigger.STORAGE_UNAVAILABLE in state.triggers
    assert not state.may_open_new_exposure
    assert state.may_manage_existing_exposure
    with pytest.raises(SafeModeError, match="health unreadable"):
        svc.release(operator_ack=True)
    assert svc.path.read_bytes() == original


def test_release_rechecks_storage_health_before_writing_normal(tmp_path, monkeypatch):
    from app.services import db
    from app.services.safe_mode import SafeModeError

    svc = SafeModeService(tmp_path / "safe.json")
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    original = svc.path.read_bytes()
    observations = iter([{}, {"error": "new storage fault"}])
    monkeypatch.setattr(db, "storage_fault", lambda: next(observations))
    with pytest.raises(SafeModeError, match="new storage fault"):
        svc.release(operator_ack=True)
    assert svc.path.read_bytes() == original


def test_revision_compare_occurs_inside_transition_lock(tmp_path):
    from app.services.safe_mode import SafeModeError

    svc = SafeModeService(tmp_path / "safe.json")
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    observed, revision = svc.read_with_revision()
    assert observed.active and revision
    svc.engage(trigger=SafeModeTrigger.PROTECTION_FAILURE)
    saved = svc.path.read_bytes()
    with pytest.raises(SafeModeError, match="changed"):
        svc.release(operator_ack=True, expected_revision=revision)
    assert svc.path.read_bytes() == saved
    assert SafeModeTrigger.PROTECTION_FAILURE in svc.read().triggers


def test_missing_revision_cannot_overwrite_concurrent_initialization(tmp_path):
    from app.services.safe_mode import SafeModeError

    svc = SafeModeService(tmp_path / "safe.json")
    _, revision = svc.read_with_revision()
    assert revision == "missing"
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    with pytest.raises(SafeModeError, match="changed"):
        svc.initialise(operator_ack=True, expected_revision=revision)
    assert svc.read().active


def test_read_with_revision_does_not_issue_token_for_changed_file(tmp_path, monkeypatch):
    svc = SafeModeService(tmp_path / "safe.json")
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    original = svc._decode_snapshot

    def decode_with_new_file(raw):
        state = original(raw)
        svc.path.write_text('{"state":"SAFE_MODE","triggers":["PROTECTION_FAILURE"]}')
        return state

    monkeypatch.setattr(svc, "_decode_snapshot", decode_with_new_file)
    state, revision = svc.read_with_revision()
    assert revision is None
    assert state.active


@pytest.mark.parametrize("raw", [
    b'{"state":"SAFE_MODE","state":"NORMAL"}',
    b'{"state":"NORMAL","triggers":["OPERATOR"],"triggers":[]}',
    b'{"state":"NORMAL","extra":{"duplicate":1,"duplicate":2}}',
    b'{"state":"NORMAL","extra":NaN}',
    b'{"state":"NORMAL","entered_at":"previous halt"}',
    b'{"state":"SAFE_MODE","triggers":[]}',
])
def test_ambiguous_safety_record_never_authorizes_entries(tmp_path, raw):
    path = tmp_path / "safe.json"
    path.write_bytes(raw)
    svc = SafeModeService(path)
    state, revision = svc.read_with_revision()
    assert state.active
    assert SafeModeTrigger.SAFETY_STATE_UNAVAILABLE in state.triggers
    assert not svc.may_open_new_exposure()
    assert state.may_manage_existing_exposure
    assert revision is not None


@pytest.mark.parametrize("kind", ["symlink", "dangling", "directory", "fifo", "oversized"])
def test_unsafe_safety_file_never_issues_review_revision(tmp_path, kind):
    import os

    path = tmp_path / "safe.json"
    if kind == "symlink":
        target = tmp_path / "target.json"
        target.write_text('{"state":"NORMAL"}')
        path.symlink_to(target)
    elif kind == "dangling":
        path.symlink_to(tmp_path / "absent.json")
    elif kind == "directory":
        path.mkdir()
    elif kind == "fifo":
        os.mkfifo(path)
    else:
        path.write_bytes(b' ' * 1_048_577)
    svc = SafeModeService(path)
    state, revision = svc.read_with_revision()
    assert state.active and revision is None
    assert svc.file_revision() is None
    assert not svc.may_open_new_exposure()


def test_reviewed_revision_is_digest_of_exact_decoded_bytes(tmp_path):
    import hashlib

    raw = b'{"state":"SAFE_MODE","triggers":["OPERATOR"],"reason":"reviewed"}'
    path = tmp_path / "safe.json"
    path.write_bytes(raw)
    state, revision = SafeModeService(path).read_with_revision()
    assert state.active and state.reason == "reviewed"
    assert revision == hashlib.sha256(raw).hexdigest()


def test_failed_normal_directory_sync_never_authorizes_entries(tmp_path, monkeypatch):
    import os
    import stat
    from app.services.safe_mode import SafeModeError

    svc = SafeModeService(tmp_path / "safe.json")
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    _, revision = svc.read_with_revision()
    original = os.fsync
    directories = 0

    def fail_second_directory(fd):
        nonlocal directories
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            directories += 1
            if directories == 2:
                raise OSError("state directory sync failed")
        return original(fd)

    monkeypatch.setattr(os, "fsync", fail_second_directory)
    with pytest.raises(OSError, match="state directory sync failed"):
        svc.release(expected_revision=revision)
    assert json.loads(svc.path.read_text())["state"] == NORMAL
    assert svc._pending_normal_path.exists()
    restarted = SafeModeService(svc.path)
    assert restarted.read().active
    assert restarted.file_revision() is None
    assert not restarted.may_open_new_exposure()
    assert restarted.read().may_manage_existing_exposure
    with pytest.raises(SafeModeError, match="changed"):
        restarted.release(operator_ack=True, expected_revision=revision)

    monkeypatch.setattr(os, "fsync", original)
    recovered = restarted.engage(trigger=SafeModeTrigger.OPERATOR)
    assert not restarted._pending_normal_path.exists()
    assert SafeModeTrigger.SAFETY_STATE_UNAVAILABLE in recovered.triggers
    with pytest.raises(SafeModeError, match="refusing"):
        restarted.release()
    assert restarted.read().active


def test_normal_marker_sync_failure_preserves_previous_halt(tmp_path, monkeypatch):
    import os
    import stat

    svc = SafeModeService(tmp_path / "safe.json")
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    before = svc.path.read_bytes()
    original = os.fsync

    def fail_directory(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError("marker directory sync failed")
        return original(fd)

    monkeypatch.setattr(os, "fsync", fail_directory)
    with pytest.raises(OSError, match="marker directory sync failed"):
        svc.release()
    assert svc.path.read_bytes() == before
    assert svc._pending_normal_path.exists()
    assert SafeModeService(svc.path).read().active


def test_successful_normal_transition_retires_marker(tmp_path):
    svc = SafeModeService(tmp_path / "safe.json")
    svc.initialise(operator_ack=True)
    assert not svc._pending_normal_path.exists()
    svc.engage(trigger=SafeModeTrigger.OPERATOR)
    svc.release()
    assert not svc._pending_normal_path.exists()
    assert SafeModeService(svc.path).may_open_new_exposure()
