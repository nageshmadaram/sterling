"""An operator acknowledgement cannot substitute for an exact fresh observation."""
from datetime import datetime, timedelta, timezone

import pytest

from app.core.deployment_identity import (
    DeploymentIdentityStore,
    EXPECTED_ENV,
    accept_observed_registration,
)

IP = "203.0.113.7"
OLD = "203.0.113.8"
SHA = "a" * 40
NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(EXPECTED_ENV, raising=False)
    result = DeploymentIdentityStore(tmp_path / "identity.json")
    result.register(OLD, source="test")
    return result


def observe(store, *, ip=IP, sha=SHA, host="host", age=0):
    store.record(
        host_id=host, outbound_ip=ip, runtime_sha=sha,
        observed_at=(NOW - timedelta(minutes=age)).isoformat(),
    )


def accept(store, **overrides):
    args = dict(acknowledged=True, runtime_sha=SHA, host_id="host",
                by="operator", store=store, now=NOW)
    args.update(overrides)
    return accept_observed_registration(IP, **args)


def test_fresh_acknowledged_registration_retains_history(store):
    observe(store)
    row = accept(store)
    assert row["registered_ip"] == IP
    assert row["previous"][-1]["registered_ip"] == OLD
    assert row["source"] == "operator-whitelist-acknowledgement"
    assert len(store.read()) == 1


@pytest.mark.parametrize("kwargs", [
    {"age": 6}, {"age": -1}, {"sha": "b" * 40},
    {"host": "other"}, {"ip": OLD},
])
def test_rejects_wrong_observations(store, kwargs):
    observe(store, **kwargs)
    with pytest.raises(ValueError):
        accept(store)
    assert store.registration()["registered_ip"] == OLD


def test_requires_ack_and_observation(store):
    with pytest.raises(ValueError, match="observation"):
        accept(store)
    observe(store)
    with pytest.raises(ValueError, match="acknowledgement"):
        accept(store, acknowledged=False)
    assert store.registration()["registered_ip"] == OLD


def test_environment_registration_is_authoritative(store, monkeypatch):
    observe(store)
    monkeypatch.setenv(EXPECTED_ENV, OLD)
    with pytest.raises(ValueError, match="authoritative"):
        accept(store)
    assert store.registration()["registered_ip"] == OLD


def test_unreadable_registration_is_not_overwritten(store):
    observe(store)
    store.registration_path.write_text("broken")
    with pytest.raises(RuntimeError):
        accept(store)
    assert store.registration_path.read_text() == "broken"
