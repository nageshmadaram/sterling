"""Integration boundaries for option-point Snapback research and quote plans."""
from dataclasses import replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.endpoints import config as api
from app.services.snapback_readiness import LiveConditions
from app.engines.snapback import SnapbackConfig, descriptor, validate
from app.engines.snapback.models import IST, SnapbackSignal
from app.services import snapback, snapback_validation


CFG = SnapbackConfig(trading_mode="scalp", enabled=True)
USER = SimpleNamespace(user_id="scalp-test")


def signal():
    return SnapbackSignal(symbol="NIFTY", side="fade_up", direction="BEARISH",
                          option_type="PE", timestamp_ms=1_788_928_200_000,
                          entry=25000, mean_target=24990, stretch=2, atr=10,
                          realized_vol=0.2, assumed_iv=0.2, level=25010,
                          strength="MODERATE", reasons=("confirmed reversal",))


@pytest.mark.parametrize("values", [
    {"trading_mode": "fast"}, {"scalp_timeframe_minutes": 2},
    {"scalp_max_hold_bars": 2.5}, {"scalp_max_hold_bars": True},
    {"scalp_stop_points": float("nan")}, {"scalp_fixed_cost_inr": float("inf")},
    {"scalp_risk_pct": 3, "scalp_daily_loss_pct": 2},
    {"scalp_entry_end_minute": 920, "scalp_square_off_minute": 910},
    {"scalp_lock_points": 5}, {"scalp_runner_max_bars": 10},
    {"enabled": "false"},
])
def test_invalid_risk_time_and_boolean_settings_are_rejected(values):
    with pytest.raises(ValueError):
        validate(values, CFG)


def test_intraday_can_select_near_expiry_without_inactive_swing_horizon():
    assert validate({"min_dte": 2, "max_dte": 10}, CFG).min_dte == 2
    with pytest.raises(ValueError, match="hold_days"):
        validate({"min_dte": 2, "max_dte": 10}, SnapbackConfig())


@pytest.mark.asyncio
@pytest.mark.parametrize("age", [11, -6, 3600])
async def test_intraday_refuses_stale_or_future_quote(age):
    client = SimpleNamespace(get_quote=AsyncMock(return_value={"NFO:OPTION": {
        "depth": {"buy": [{"price": 99}], "sell": [{"price": 100}]},
        "oi": 100_000, "timestamp": datetime.now(IST) - timedelta(seconds=age),
    }}))
    quote = await snapback._quote_for(client, {"exchange": "NFO", "symbol": "OPTION"}, CFG)
    assert quote["premium"] is None
    assert any("stale" in b for b in quote["blockers"])


@pytest.mark.asyncio
async def test_valid_buy_plan_references_ask_instead_of_mid():
    client = SimpleNamespace(get_quote=AsyncMock(return_value={"NFO:OPTION": {
        "depth": {"buy": [{"price": 99}], "sell": [{"price": 100}]},
        "oi": 100_000, "timestamp": datetime.now(IST),
    }}))
    quote = await snapback._quote_for(client, {"exchange": "NFO", "symbol": "OPTION"}, CFG)
    assert quote["premium"] == 100
    assert quote["blockers"] == []


@pytest.mark.asyncio
async def test_nonfinite_quote_cannot_become_a_plan_or_json_price():
    client = SimpleNamespace(get_quote=AsyncMock(return_value={"NFO:OPTION": {
        "depth": {"buy": [{"price": 99}], "sell": [{"price": float("inf")}]},
        "oi": float("nan"), "last_price": float("nan"), "timestamp": datetime.now(IST),
    }}))
    quote = await snapback._quote_for(client, {"exchange": "NFO", "symbol": "OPTION"}, CFG)
    assert quote["premium"] is None
    assert quote["ask"] is None and quote["ltp"] is None
    assert quote["blockers"]


def test_intraday_row_maps_real_premium_economics_without_promising_execution():
    row = snapback._row(signal(), CFG, contract={"lot_size": 50, "symbol": "OPTION"},
                       quote={"premium": 100, "bid": 99, "ask": 100}, blocked=None,
                       underlying_token=1)
    assert row["premium"] == 100
    assert row["target_premium"] > 105  # net RR after costs requires a larger target
    assert row["planned_risk_inr"] <= CFG.capital_inr * CFG.scalp_risk_pct / 100
    assert row["net_target_inr"] >= row["planned_risk_inr"]
    assert row["round_trip_cost_points"] == 1
    assert row["premium_is_modelled"] is False
    assert row["modelled_premium"] is None
    assert row["state"] == "armed" and row["reason"] is None
    assert row["execution_eligible"] is False


def test_an_intraday_row_that_cannot_be_planned_stays_unarmed_and_says_why():
    row = snapback._row(signal(), CFG, contract={"lot_size": 50, "symbol": "OPTION"},
                       quote={"premium": 100, "bid": 99, "ask": 100}, blocked="spread 3% wider than 2%",
                       underlying_token=1)
    assert row["state"] == "watching" and row["reason"] == "spread 3% wider than 2%"
    tiny = replace(CFG, capital_inr=1000.0)
    row = snapback._row(signal(), tiny, contract={"lot_size": 50, "symbol": "OPTION"},
                       quote={"premium": 100, "bid": 99, "ask": 100}, blocked=None,
                       underlying_token=1)
    assert row["state"] == "watching" and row["reason"] and row["lots"] == 0


def test_no_intraday_quote_does_not_fall_back_to_black_scholes():
    row = snapback._row(signal(), CFG, contract={"lot_size": 50}, quote=None,
                       blocked="no quote", underlying_token=1)
    assert row["premium"] is None
    assert row["modelled_premium"] is None
    assert row["lots"] == 0


@pytest.mark.asyncio
async def test_intraday_scan_uses_minute_tape_and_quote_even_with_swing_hedge_defaults(monkeypatch):
    from app.services.exchanges.kite import accounts
    client = SimpleNamespace(search_instruments=AsyncMock(return_value=[]))
    item = SimpleNamespace(name="NIFTY", token=1, tradingsymbol="NIFTY", option_exchange="NFO")
    minute_fetch = AsyncMock(return_value=[{"time": 1}])
    monkeypatch.setattr(snapback, "get_config", lambda uid=None: CFG)
    monkeypatch.setattr(accounts, "get_active", lambda uid: object())
    monkeypatch.setattr(accounts, "acquire_client", AsyncMock(return_value=client))
    monkeypatch.setattr(snapback, "resolve_universe", lambda *a, **k: [item])
    monkeypatch.setattr(snapback, "_intraday_candles", minute_fetch)
    monkeypatch.setattr(snapback, "_candles", AsyncMock(side_effect=AssertionError("daily candles used")))
    monkeypatch.setattr(snapback, "evaluate_symbol", lambda *a, **k: [signal()])
    monkeypatch.setattr(snapback, "_contract_for", AsyncMock(return_value={"lot_size": 50, "symbol": "OPTION"}))
    monkeypatch.setattr(snapback, "_quote_for", AsyncMock(return_value={
        "premium": 100, "bid": 99, "ask": 100, "blockers": [],
    }))
    snapback._state.pop("scan-intraday-test", None)
    body = await snapback.scan_once("scan-intraday-test")
    assert minute_fetch.await_count == 1
    assert body["failures"] == []
    assert body["scanned"] == 1 and len(body["rows"]) == 1
    assert body["rows"][0]["premium"] == 100
    assert body["rows"][0]["trading_mode"] == "scalp"
    assert body["rows"][0]["execution_eligible"] is False


def test_daily_history_and_promotion_cannot_be_reused_for_intraday(monkeypatch):
    monkeypatch.setattr(snapback, "get_config", lambda uid=None: CFG)
    monkeypatch.setattr(snapback_validation, "load", lambda: {
        "promoted": True, **snapback_validation.current_manifest(CFG),
    })
    assert snapback.recent_signals(USER.user_id) == []
    assert descriptor(CFG)["validated"] is False
    assert descriptor(CFG)["calibrated_fields"] == []
    # Each runtime lane still reports the evidence limitation independently.
    assert snapback_validation.auto_execution_blocker(CFG) is None
    assert snapback_validation.auto_execution_blocker(replace(CFG, trading_mode="intraday")) is None
    assert "daily evidence does not apply" in snapback_validation.evidence_advisory(CFG)
    monkeypatch.setattr("app.services.snapback_readiness.live_conditions",
                        lambda uid, cfg=None, account_id="": LiveConditions())
    body = snapback.snapshot(USER.user_id)
    assert body["capabilities"]["option_tape_replay"] is True
    assert body["capabilities"]["replay"] is False
    assert body["capabilities"]["auto_execution"]["available"] is True
    assert "not connected" not in body["capabilities"]["auto_execution"]["reason"]
    assert body["capabilities"]["manual_execution"]["single_leg"] is True
    assert body["capabilities"]["manual_execution"]["hedge"] is False


@pytest.mark.asyncio
async def test_timeframe_specific_cache_cannot_reuse_daily_or_other_minute_bars():
    st = snapback.ScanState()
    client = SimpleNamespace(get_candles=AsyncMock(side_effect=[["daily"], ["1m"], ["5m"]]))
    assert await snapback._candles(client, st, 1, "NIFTY") == ["daily"]
    assert await snapback._intraday_candles(client, st, 1, "NIFTY", CFG) == ["1m"]
    assert await snapback._intraday_candles(client, st, 1, "NIFTY", replace(CFG, scalp_timeframe_minutes=5)) == ["5m"]
    assert await snapback._intraday_candles(client, st, 1, "NIFTY", CFG) == ["1m"]
    assert [c.args[1] for c in client.get_candles.call_args_list] == ["1D", "1m", "5m"]


def request_data():
    start = datetime(2026, 9, 14, 9, 15, tzinfo=IST).timestamp()
    rows = [dict(time=start + i * 60, open=100, high=101, low=99, close=100) for i in range(35)]
    return dict(symbol="NIFTY", option_symbol="TEST_OPTION", option_type="PE", lot_size=50,
                underlying=rows, option_candles=[dict(r) for r in rows], settings={"trading_mode": "scalp"})


def test_replay_endpoint_does_not_save_config_or_claim_validation(monkeypatch):
    monkeypatch.setattr(snapback, "get_config", lambda uid=None: SnapbackConfig())
    monkeypatch.setattr(snapback, "set_config", lambda *a, **k: pytest.fail("research must not persist settings"))
    result = api.snapback_replay_intraday(api.SnapbackIntradayReplayRequest(**request_data()), USER)
    assert result["research_only"] is True
    assert result["validation_status"] == "unvalidated_intraday_research"
    assert result["trade_count"] == 0
    assert "not independently verified" in result["data_source"]


@pytest.mark.parametrize("kind", ["duplicate", "missing", "ohlc"])
def test_replay_endpoint_refuses_sample_corruption(monkeypatch, kind):
    monkeypatch.setattr(snapback, "get_config", lambda uid=None: CFG)
    body = request_data()
    if kind == "duplicate":
        body["option_candles"][5]["time"] = body["option_candles"][4]["time"]
    elif kind == "missing":
        body["option_candles"].pop(5)
    else:
        body["option_candles"][5]["high"] = 90
    with pytest.raises(HTTPException) as error:
        api.snapback_replay_intraday(api.SnapbackIntradayReplayRequest(**body), USER)
    assert error.value.status_code == 422


def test_replay_schema_rejects_nonfinite_prices_and_fractional_lots():
    body = request_data()
    body["underlying"][0]["open"] = float("nan")
    with pytest.raises(ValidationError):
        api.SnapbackIntradayReplayRequest(**body)
    body = request_data()
    body["lot_size"] = 1.5
    with pytest.raises(ValidationError):
        api.SnapbackIntradayReplayRequest(**body)

@pytest.mark.asyncio
async def test_readiness_reports_the_real_blockers_not_a_missing_adapter(monkeypatch):
    monkeypatch.setattr(snapback, "get_config", lambda _uid=None: SnapbackConfig(enabled=True))
    monkeypatch.setattr(snapback, "status", lambda _uid=None: SimpleNamespace(config_generation=7))
    monkeypatch.setattr(
        "app.services.snapback_readiness.live_conditions",
        lambda uid, cfg=None, account_id="": LiveConditions(blockers=["kill_switch"]),
    )

    body = await api.snapback_readiness(USER)

    assert body["operational_mode"] == "BLOCKED"
    assert body["is_live_eligible"] is False
    assert body["config_generation"] == 7
    assert body["blockers"] == ["kill_switch"]
    assert "kill switch" in body["blocker_text"][0].lower()
    assert not any("not connected" in item for item in body["blocker_text"])


@pytest.mark.asyncio
async def test_readiness_is_live_when_nothing_blocks_it(monkeypatch):
    monkeypatch.setattr(snapback, "get_config",
                        lambda _uid=None: SnapbackConfig(enabled=True, auto_execute=True))
    monkeypatch.setattr(snapback, "status", lambda _uid=None: SimpleNamespace(config_generation=1))
    monkeypatch.setattr("app.services.snapback_readiness.live_conditions",
                        lambda uid, cfg=None, account_id="": LiveConditions())

    body = await api.snapback_readiness(USER)

    assert body["is_live_eligible"] is True
    assert body["operational_mode"] == "LIVE_AUTO"
    assert body["blockers"] == []


@pytest.mark.asyncio
async def test_readiness_names_the_session_separately_from_a_fault(monkeypatch):
    monkeypatch.setattr(snapback, "get_config", lambda _uid=None: SnapbackConfig(enabled=True))
    monkeypatch.setattr(snapback, "status", lambda _uid=None: SimpleNamespace(config_generation=1))
    monkeypatch.setattr("app.services.snapback_readiness.live_conditions",
                        lambda uid, cfg=None, account_id="": LiveConditions(
                            session=["session_closed"], auto_off=True))

    body = await api.snapback_readiness(USER)

    assert body["is_live_eligible"] is True          # nothing is faulted
    assert body["manual_eligible_now"] is False      # ... but the market is closed
    assert body["session"] == ["session_closed"]
    assert body["operational_mode"] == "LIVE_MANUAL"


@pytest.mark.asyncio
async def test_readiness_flags_a_configuration_the_live_path_cannot_run(monkeypatch):
    monkeypatch.setattr(snapback, "get_config",
                        lambda _uid=None: SnapbackConfig(enabled=True, short_leg_delta=0.3))
    monkeypatch.setattr(snapback, "status", lambda _uid=None: SimpleNamespace(config_generation=1))
    monkeypatch.setattr("app.services.snapback_readiness.live_conditions",
                        lambda uid, cfg=None, account_id="": LiveConditions())

    body = await api.snapback_readiness(USER)

    assert body["is_live_eligible"] is False
    assert "spreads_not_supported_live" in body["blockers"]
    assert body["auto_execution_blocker"].startswith("Spread")


@pytest.mark.parametrize("flag", ["use_pcr_filter", "use_oi_filter", "use_vwap_filter"])
def test_unsupported_intraday_filter_reaches_manual_plan_and_dispatcher(flag, monkeypatch):
    from app.services import snapback_dispatcher as dispatcher
    from app.services.snapback_plan_producer import unsupported_config_reasons
    from app.services import snapback_readiness

    cfg = replace(CFG, **{flag: True})
    reason = f"unsupported_entry_filter:{flag}"
    assert reason in unsupported_config_reasons(cfg)
    monkeypatch.setattr(snapback_readiness, "safety_blockers", lambda *a, **k: [])
    monkeypatch.setattr(snapback_readiness, "gate_blockers", lambda *a, **k: [])
    monkeypatch.setattr(dispatcher, "hedge_incomplete", lambda *a, **k: False)
    positions = SimpleNamespace(list=lambda *a, **k: [])
    for auto in (True, False):
        reasons = dispatcher.origination_blockers("scalp-test", cfg, auto=auto, positions=positions)
        assert reasons.count(reason) == 1
    assert reason not in unsupported_config_reasons(replace(cfg, **{flag: False}))


def test_unsupported_spread_is_refused_at_dispatcher_boundary(monkeypatch):
    from app.services import snapback_dispatcher as dispatcher
    from app.services import snapback_readiness

    monkeypatch.setattr(snapback_readiness, "safety_blockers", lambda *a, **k: [])
    monkeypatch.setattr(snapback_readiness, "gate_blockers", lambda *a, **k: [])
    monkeypatch.setattr(dispatcher, "hedge_incomplete", lambda *a, **k: False)
    cfg = replace(CFG, short_leg_delta=0.3)
    reasons = dispatcher.origination_blockers("scalp-test", cfg, auto=False,
                                             positions=SimpleNamespace(list=lambda *a, **k: []))
    assert "spreads_not_supported_live" in reasons


@pytest.mark.parametrize("mode,tf,hold,runner", [
    ("swing", 1, 20, 60), ("scalp", 1, 20, 60),
    ("ultra_scalping", 1, 20, 20), ("intraday", 15, 16, 24),
    ("overnight", 60, 18, 18),
])
def test_mode_transition_restores_valid_timeframe_and_holding_defaults(mode, tf, hold, runner):
    initial = validate({"trading_mode": "overnight" if mode != "overnight" else "swing"}, SnapbackConfig())
    updated = validate({"trading_mode": mode}, initial)
    assert (updated.scalp_timeframe_minutes, updated.scalp_max_hold_bars,
            updated.scalp_runner_max_bars) == (tf, hold, runner)
    assert updated.min_dte == initial.min_dte
    assert updated.max_dte == initial.max_dte
