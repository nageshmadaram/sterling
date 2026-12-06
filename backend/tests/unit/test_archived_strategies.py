from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from fastapi import HTTPException
from app.services import archived_strategies as archive, db
from app.core.release_scope import may_originate
from app.api.v1.endpoints import config

@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("STERLING_DB_PATH", str(tmp_path / "archive.db"))
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "archive.db"))
    monkeypatch.setattr(db, "_available", True)
    db.init()

@pytest.mark.parametrize("sid", archive.CATALOG)
def test_default_off_persisted_and_user_isolated(sid):
    assert not archive.enabled("alice", sid)
    archive.set_enabled("alice", sid, True)
    assert archive.enabled("alice", sid)
    assert not archive.enabled("bob", sid)
    assert not may_originate(sid, "alice")
    archive.set_enabled("alice", sid, False)
    assert not archive.enabled("alice", sid)
    assert not may_originate(sid, "alice")

@pytest.mark.parametrize("sid", ["adaptive_edge", "intraday"])
def test_restoring_does_not_restore_old_auto(sid):
    import importlib
    module = importlib.import_module(f"app.services.{sid}")
    db.set_config_strict(f"{sid}_config:alice", '{"enabled":true,"auto_execute":true}')
    archive.set_enabled("alice", sid, True)
    assert module.get_config("alice").enabled
    assert not module.get_config("alice").auto_execute
    archive.set_enabled("alice", sid, False)
    assert not module.get_config("alice").enabled

@pytest.mark.parametrize("raw", ['TRUE', '1', '"true"', '{"enabled":true}'])
def test_malformed_permission_never_grants_entry(raw):
    db.set_config_strict("archived_strategy_enabled:alice:intraday", raw)
    assert not archive.enabled("alice", "intraday")

def test_unavailable_store_denies_entry_and_save(monkeypatch):
    monkeypatch.setattr(db, "_available", False)
    assert not archive.enabled("alice", "intraday")
    with pytest.raises(db.ControlPlaneUnavailableError):
        archive.set_enabled("alice", "intraday", True)

def test_failed_native_write_keeps_permission_revoked(monkeypatch):
    archive.set_enabled("alice", "intraday", True)
    original = db.set_config_strict
    def write(key, value):
        if key.startswith("intraday_config"):
            raise db.ControlPlaneUnavailableError("unavailable")
        original(key, value)
    monkeypatch.setattr(db, "set_config_strict", write)
    with pytest.raises(db.ControlPlaneUnavailableError):
        archive.set_enabled("alice", "intraday", False)
    assert not archive.enabled("alice", "intraday")

def test_unknown_strategy_and_non_boolean_rejected():
    with pytest.raises(ValueError):
        archive.set_enabled("alice", "arbitrary", True)
    with pytest.raises(ValidationError):
        config.ArchivedStrategyUpdate(enabled="true")

@pytest.mark.asyncio
async def test_enabled_scan_uses_authenticated_owner(monkeypatch):
    archive.set_enabled("alice", "intraday", True)
    import app.services.intraday as intraday
    seen = []
    async def scan(uid):
        seen.append(uid)
        return {"rows": []}
    monkeypatch.setattr(intraday, "scan_once", scan)
    assert await config.intraday_scan(SimpleNamespace(user_id="alice")) == {"rows": []}
    assert seen == ["alice"]
    with pytest.raises(HTTPException) as exc:
        await config.intraday_scan(SimpleNamespace(user_id="bob"))
    assert exc.value.status_code == 410

@pytest.mark.asyncio
async def test_storage_failure_route_is_503(monkeypatch):
    monkeypatch.setattr(db, "_available", False)
    with pytest.raises(HTTPException) as exc:
        await config.archived_strategies(SimpleNamespace(user_id="alice"))
    assert exc.value.status_code == 503


@pytest.mark.kite_features('alice')
@pytest.mark.asyncio
async def test_enabled_archive_still_cannot_originate_live_risk(monkeypatch):
    from app.services.execution_service import CanonicalExecutionService, ExecutionRequest
    monkeypatch.setenv("ENVIRONMENT", "production")
    archive.set_enabled("alice", "intraday", True)
    result = await CanonicalExecutionService().submit_order(ExecutionRequest(
        uid="alice", account_id="acct", strategy_id="intraday", generation_id="g",
        signal_id="s", exchange="NFO", symbol="OPTION", side="BUY", quantity=1))
    assert not result.success
    assert result.status == "REJECTED_OUTSIDE_RELEASE_SCOPE"
    assert "observation/management only" in result.error

@pytest.mark.asyncio
async def test_settings_require_owner_identity():
    with pytest.raises(HTTPException) as exc:
        await config.archived_strategies(SimpleNamespace())
    assert exc.value.status_code == 401

def test_gamma_archive_restore_is_virtual_only():
    assert not may_originate("gamma_move", "alice")
    assert not may_originate("gamma_move", "sim:alice")
    archive.set_enabled("alice", "gamma_move", True)
    assert archive.enabled("sim:alice", "gamma_move")
    assert may_originate("gamma_move", "sim:alice")
    assert not may_originate("gamma_move", "alice")
    assert not may_originate("gamma_move", "sim:bob")
    archive.set_enabled("alice", "gamma_move", False)
    assert not may_originate("gamma_move", "sim:alice")


@pytest.mark.asyncio
async def test_gamma_archive_denies_scan_and_arm_before_native_config(monkeypatch):
    from app.services import gamma_move_runner as runner

    def unexpected(*args, **kwargs):
        pytest.fail("archived strategy must not begin new activity")

    monkeypatch.setattr(runner, "get_config", unexpected)
    assert (await runner.scan_once("alice"))["message"] == "strategy archived"
    assert (await runner.arm("alice", "old-signal"))["code"] == "strategy_archived"
    assert runner.auto_execute("alice") is False


@pytest.mark.asyncio
async def test_gamma_archived_tick_still_manages_owned_position(monkeypatch):
    from app.services import gamma_move_runner as runner

    position = SimpleNamespace(
        instrument=SimpleNamespace(instrument_id=123, tradingsymbol="OPTION")
    )
    seen = []

    def unexpected(*args, **kwargs):
        pytest.fail("archived strategy must not process new setup ticks")

    async def manage(uid, pos, ltp):
        seen.append((uid, pos, ltp))
        return "managed"

    monkeypatch.setattr(runner, "get_config", unexpected)
    monkeypatch.setattr(runner.positions_store, "open_positions", lambda uid: [position])
    monkeypatch.setattr(runner, "_manage_position_tick", manage)
    result = await runner.on_ticks("alice", [{"instrument_token": 123, "last_price": 42}])
    assert result == "managed"
    assert seen == [("alice", position, 42.0)]


@pytest.mark.parametrize("sid", ["ema_trend", "vector"])
def test_new_archive_permission_is_owner_scoped_and_virtual_alias_normalized(sid):
    assert not archive.enabled("alice", sid)
    assert not archive.enabled("sim:alice", sid)
    archive.set_enabled("alice", sid, True)
    assert archive.enabled("sim:alice", sid)
    assert not archive.enabled("bob", sid)
    assert not may_originate(sid, "alice")
    assert may_originate(sid, "sim:alice") is (sid == "ema_trend")
    archive.set_enabled("alice", sid, False)
    assert not may_originate(sid, "sim:alice")


@pytest.mark.asyncio
async def test_archived_ema_denies_scan_and_new_plan_before_native_state(monkeypatch):
    from app.services.ema_trend import scanner, execution, repository
    def unexpected(*args, **kwargs):
        pytest.fail("archived strategy must not read native admission state")
    monkeypatch.setattr(scanner.config_store, "get", unexpected)
    with pytest.raises(repository.Conflict, match="STRATEGY_ARCHIVED"):
        scanner.start_scan("alice", None, 1)
    with pytest.raises(repository.Conflict, match="STRATEGY_ARCHIVED"):
        await execution.build_plan("alice", "old-signal", 1)


def test_archived_vector_rejects_new_references_and_publication(monkeypatch):
    from app.services import vector_runtime
    from app.services.vector_worker import Worker
    worker = object.__new__(Worker)
    worker.archive_permission = lambda: archive.enabled("alice", "vector")
    assert worker.entry_allowed(None) is False
    assert vector_runtime.published("alice", "account", [], None) is None
