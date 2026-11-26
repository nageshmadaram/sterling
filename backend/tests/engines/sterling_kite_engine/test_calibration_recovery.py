import pytest

from app.services.calibration import CalibrationService


def test_canonical_calibration_event_is_deduplicated_across_restarts(tmp_path):
    path = str(tmp_path / "calibration.db")
    first = CalibrationService(path)
    assert first.record_trade_once("position-1", -12.5, "options")
    second = CalibrationService(path)
    assert second.record_trade_once("position-1", -12.5, "options")
    assert second.trade_count() == 1
    assert second.record_trade_once("position-2", 5., "options")
    assert CalibrationService(path).trade_count() == 2


def test_canonical_calibration_conflicting_replay_refused(tmp_path):
    service = CalibrationService(str(tmp_path / "calibration.db"))
    service.record_trade_once("position-1", 5., "options")
    with pytest.raises(ValueError, match="calibration_event_conflict"):
        service.record_trade_once("position-1", -5., "options")
    assert service.trade_count() == 1


def test_scoped_history_does_not_pool_owners_accounts_modes_or_generations(tmp_path):
    from app.services.simulation.identity import sim_account_id
    path = str(tmp_path / "scopes.db")
    svc = CalibrationService(path)
    base = dict(uid="u", account_id="a", mode="LIVE", generation_id="v1")
    for i, scope in enumerate([
        {**base, "uid": "other"}, {**base, "account_id": "other"},
        {**base, "mode": "PAPER"}, {**base, "generation_id": "v2"},
        {**base, "uid": "sim:u", "account_id": sim_account_id("u"), "mode": "SIMULATION"},
    ]):
        for n in range(10):
            svc.record_scoped_trade_once(f"{i}-{n}", 10., "options", **scope)
    for n in range(10):
        svc.record_trade(100., "options")
    assert svc.scoped_gross_diagnostics(**base)["gross_win_rate"] is None
    for n in range(10):
        svc.record_scoped_trade_once(f"live-{n}", -1., "options", **base)
    result = CalibrationService(path).scoped_gross_diagnostics(**base)
    assert result["sample_count"] == 10 and result["gross_win_rate"] == 0
    assert result["sizing_authorized"] is False
    assert svc.trade_count() == 10


def test_scoped_event_cannot_be_relabelled_or_pooled(tmp_path):
    svc = CalibrationService(str(tmp_path / "scope.db"))
    scope = dict(uid="u", account_id="a", mode="LIVE", generation_id="v1")
    assert svc.record_scoped_trade_once("event", 1., "options", **scope)
    assert svc.record_scoped_trade_once("event", 1., "options", **scope)
    with pytest.raises(ValueError, match="calibration_event_conflict"):
        svc.record_scoped_trade_once("event", 1., "options", **{**scope, "mode": "PAPER"})
    with pytest.raises(ValueError, match="cannot_be_pooled"):
        svc.record_trade_once("event", 1., "options")
    svc.record_trade_once("legacy", 1., "options")
    with pytest.raises(ValueError, match="scope_unknown"):
        svc.record_scoped_trade_once("legacy", 1., "options", **scope)


def test_transport_calibration_mode_requires_matching_virtual_identity():
    from types import SimpleNamespace
    from app.services.calibration import canonical_calibration_mode
    from app.services.simulation.identity import sim_account_id
    live = SimpleNamespace(_is_paper=False, _account_id="a")
    assert canonical_calibration_mode(live, "u", "a") == "LIVE"
    assert canonical_calibration_mode(live, "u", "b") is None
    simulated = SimpleNamespace(_is_paper=True, _is_simulated=True, _account_id=sim_account_id("u"))
    assert canonical_calibration_mode(simulated, "sim:u", simulated._account_id) == "SIMULATION"
    assert canonical_calibration_mode(simulated, "u", simulated._account_id) is None
    assert canonical_calibration_mode(simulated, "sim:other", simulated._account_id) is None
