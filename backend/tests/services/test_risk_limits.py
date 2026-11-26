"""Risk limits: MTM-aware daily loss, equity-fed drawdown breaker, live risk cap,
finalized-close correlation feed and calibration on every position close."""
from __future__ import annotations

import asyncio
import time

import pytest

from app.engines.sterling_kite_engine.schemas import MAX_RISK_PCT, EngineConfigModel
from app.services import calibration, live_safety
from app.services.kite_engine import positions, service, state


@pytest.fixture(autouse=True)
def _clean():
    live_safety.reset_all_for_tests()
    yield
    live_safety.reset_all_for_tests()
    positions.set_calibration_provider(None)


# ── H6: daily loss = realized + unrealized ───────────────────────────────────

def test_unrealized_from_net_positions_uses_open_rows_only():
    net = [
        {"quantity": 75, "unrealised": -400.0, "pnl": -900.0},           # pnl includes realized
        {"quantity": 0, "unrealised": -10_000.0},                          # closed today
        {"quantity": -50, "last_price": 110.0, "average_price": 100.0},   # derived: -500
    ]
    assert live_safety.unrealized_from_net_positions(net) == pytest.approx(-900.0)


def test_daily_loss_halts_on_realized_plus_unrealized(monkeypatch):
    live_safety.configure_daily_loss(live_safety.DailyLossConfig(soft_warn_inr=-1000, hard_halt_inr=-1500))
    monkeypatch.setattr(live_safety, "_account_daily_pnl_inr", lambda uid: -1000.0)
    assert live_safety.daily_loss_state(uid="u")["level"] == "warning"   # realized alone
    live_safety.record_open_mtm("u", -600.0)
    st = live_safety.daily_loss_state(uid="u")
    assert st["level"] == "halt" and st["pnl_inr"] == pytest.approx(-1600.0)
    assert st["realized_pnl_inr"] == pytest.approx(-1000.0)
    assert st["unrealized_pnl_inr"] == pytest.approx(-600.0) and st["mtm_known"] is True


def test_stale_mtm_snapshot_is_ignored():
    live_safety.record_open_mtm("u", -9_999.0, ts_ms=int(time.time() * 1000) - live_safety.OPEN_MTM_MAX_AGE_MS - 1)
    assert live_safety.open_mtm_inr("u") is None


def test_mtm_breach_blocks_entries_never_exits(monkeypatch):
    live_safety.configure_daily_loss(live_safety.DailyLossConfig(soft_warn_inr=-1000, hard_halt_inr=-1500))
    monkeypatch.setattr(live_safety, "_account_daily_pnl_inr", lambda uid: 0.0)
    live_safety.record_open_mtm("u", -2000.0)
    entry = live_safety.assert_safe_to_trade([], uid="u")
    assert not entry.allowed and entry.code == "daily_loss_halt"
    exit_ = live_safety.assert_safe_to_trade([], uid="u", exposure_effect="REDUCE_EXPOSURE")
    assert exit_.allowed


def test_refresh_open_mtm_reads_broker_book():
    class C:
        async def get_positions_raw(self):
            return {"net": [{"quantity": 25, "unrealised": -321.5}]}
    assert asyncio.run(live_safety.refresh_open_mtm("u", C())) == pytest.approx(-321.5)
    assert live_safety.open_mtm_inr("u") == pytest.approx(-321.5)


def test_flatten_on_breach_is_opt_in_and_round_trips():
    assert live_safety.DailyLossConfig().flatten_on_breach is False
    live_safety.configure_daily_loss(live_safety.DailyLossConfig(flatten_on_breach=True), uid="acct")
    assert live_safety.daily_loss_config("acct").flatten_on_breach is True
    live_safety.clear_daily_loss("acct")


def test_per_symbol_cap_dead_code_removed():
    assert not hasattr(live_safety, "per_symbol_cap_breach")


# ── H7: breaker on, fed equity ───────────────────────────────────────────────

def test_wire_risk_infra_defaults_on():
    assert EngineConfigModel().wire_risk_infra is True


def test_account_equity_uses_opening_balance_not_margin(monkeypatch):
    class C:
        async def get_margins(self, seg=None):
            return {"available": {"opening_balance": 500_000.0, "intraday_payin": 10_000.0,
                                  "live_balance": 20_000.0},
                    "utilised": {"payout": 5_000.0}}

        async def get_positions_raw(self):
            return {"net": [{"quantity": 75, "unrealised": -2_000.0}]}
    monkeypatch.setattr(state, "daily_realized_pnl", lambda uid: -3_000.0)
    eq, src = asyncio.run(service.account_equity_inr(C(), "u"))
    assert eq == pytest.approx(500_000 + 10_000 - 5_000 - 3_000 - 2_000)
    assert src.startswith("opening_balance")


def test_account_equity_strict_raises_when_book_unreadable():
    class C:
        async def get_margins(self, seg=None):
            return {"available": {"live_balance": 100_000.0}}

        async def get_positions_raw(self):
            raise RuntimeError("down")
    with pytest.raises(RuntimeError):
        asyncio.run(service.account_equity_inr(C(), "u"))
    eq, src = asyncio.run(service.account_equity_inr(C(), "u", strict=False))
    assert eq == pytest.approx(100_000.0) and src == "cash+unrealized"


def test_correlation_feed_ignores_repeated_bar():
    state.reset("corr")
    state.feed_correlation("corr", "NIFTY", 100.0, bar_ts_ms=1000)
    state.feed_correlation("corr", "NIFTY", 101.0, bar_ts_ms=1000)   # same bar re-scanned
    state.feed_correlation("corr", "NIFTY", 99.0, bar_ts_ms=500)     # older bar
    state.feed_correlation("corr", "NIFTY", 102.0, bar_ts_ms=2000)
    assert list(state._correlation["corr"]._closes["NIFTY"]) == [100.0, 102.0]


# ── M10: risk_pct cap ────────────────────────────────────────────────────────

@pytest.mark.parametrize("given,expected", [(25.0, MAX_RISK_PCT), (2.5, 2.0), (1.0, 1.0), (0.0, 0.1)])
def test_risk_pct_capped_at_two_percent(given, expected):
    assert EngineConfigModel(risk_pct=given).risk_pct == pytest.approx(expected)


def test_risk_pct_rejects_non_numbers_clearly():
    with pytest.raises(Exception, match="risk_pct"):
        EngineConfigModel(risk_pct=float("nan"))


# ── Calibration on every close ───────────────────────────────────────────────

class _Recorder:
    def __init__(self):
        self.trades = []

    def record_trade(self, pnl_pct, regime):
        self.trades.append((pnl_pct, regime))


def test_record_position_close_math():
    r = _Recorder()
    assert calibration.record_position_close(100.0, 110.0, "long", "otm_options", service=r)
    assert calibration.record_position_close(100.0, 110.0, "short", "futures", service=r)
    assert not calibration.record_position_close(100.0, 0.0, service=r)   # unknown exit
    assert r.trades == [(pytest.approx(10.0), "otm_options"), (pytest.approx(-10.0), "futures")]


def test_positions_close_records_trade_once_via_injected_service():
    r = _Recorder()
    positions.set_calibration_provider(lambda: r)
    positions.reset("cal")
    positions.register(positions.OpenPosition(uid="cal", symbol="NIFTYXCE", exchange="NFO", qty=75,
                                              lot_size=75, entry_premium=100.0, fill_price=100.0,
                                              status=positions.OPEN))
    positions.close("cal", "NIFTYXCE", "trail", exit_price=80.0)
    positions.close("cal", "NIFTYXCE", "trail", exit_price=80.0)   # already closed: no second record
    assert r.trades == [(pytest.approx(-20.0), "otm_options")]
    positions.reset("cal")


def test_calibration_singleton_persists_trades(tmp_path, monkeypatch):
    from app.services import db
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "cal.db"))
    monkeypatch.setattr(calibration, "calibration_service", None)
    svc = calibration.get_calibration_service()
    assert svc is calibration.get_calibration_service()
    svc.record_trade(1.5, "otm_options")
    assert calibration.CalibrationService(db_path=str(tmp_path / "cal.db")).trade_count() == 1


def test_unknown_price_stop_out_is_calibrated_at_the_stop_not_dropped():
    """Dropping stop-outs with an unknown fill would bias the win-rate upward."""
    r = _Recorder()
    positions.set_calibration_provider(lambda: r)
    positions.reset("cal")
    positions.register(positions.OpenPosition(uid="cal", symbol="NIFTYXCE", exchange="NFO", qty=75,
                                              lot_size=75, entry_premium=100.0, fill_price=100.0,
                                              stop_premium=70.0, status=positions.OPEN))
    positions.close("cal", "NIFTYXCE", "GTT stop triggered")      # broker reported no price
    assert r.trades == [(pytest.approx(-30.0), "otm_options")]
    positions.reset("cal")


def test_unknown_price_non_stop_exit_is_skipped_and_logged(caplog):
    r = _Recorder()
    positions.set_calibration_provider(lambda: r)
    positions.reset("cal")
    positions.register(positions.OpenPosition(uid="cal", symbol="NIFTYXCE", exchange="NFO", qty=75,
                                              lot_size=75, entry_premium=100.0, fill_price=100.0,
                                              stop_premium=70.0, status=positions.OPEN))
    with caplog.at_level("WARNING"):
        positions.close("cal", "NIFTYXCE", "reconciled: broker flat")
    assert r.trades == []                                         # never a fabricated return
    assert any("calibration skipped" in m for m in caplog.messages)
    positions.reset("cal")


_MTM_NOW = 1800000000000


@pytest.mark.parametrize("stamp,value,now,expected", [
    (_MTM_NOW-1, -20, _MTM_NOW, -20),
    (_MTM_NOW-300000, -20, _MTM_NOW, -20),
    (_MTM_NOW-300001, -20, _MTM_NOW, None),
    (_MTM_NOW+1, -20, _MTM_NOW, None),
    (_MTM_NOW, True, _MTM_NOW, None),
    (_MTM_NOW, float("nan"), _MTM_NOW, None),
    (_MTM_NOW, float("inf"), _MTM_NOW, None),
    (_MTM_NOW, "-20", _MTM_NOW, None),
    (_MTM_NOW, 10**400, _MTM_NOW, None),
    (_MTM_NOW-.5, -20, _MTM_NOW, None),
    (_MTM_NOW, -20, _MTM_NOW+.5, None),
    (_MTM_NOW, -20, True, None),
    (0, -20, 0, None),
    (_MTM_NOW, 0, _MTM_NOW, 0),
])
def test_mtm_cache_requires_finite_nonfuture_evidence(monkeypatch, stamp, value, now, expected):
    monkeypatch.setattr(live_safety, "_OPEN_MTM", {"u": (stamp, value)})
    assert live_safety.open_mtm_inr("u", now_ms=now) == expected


@pytest.mark.parametrize("stamp,value", [
    (_MTM_NOW+1, -20), (_MTM_NOW, True), (_MTM_NOW, float("nan")),
    (_MTM_NOW, float("inf")), (_MTM_NOW, "-20"), (_MTM_NOW, 10**400),
    (_MTM_NOW-.5, -20), (str(_MTM_NOW), -20), (True, -20),
])
def test_invalid_mtm_write_invalidates_cached_mark(monkeypatch, stamp, value):
    from types import SimpleNamespace
    monkeypatch.setattr(live_safety, "time", SimpleNamespace(time=lambda: _MTM_NOW/1000))
    monkeypatch.setattr(live_safety, "_OPEN_MTM", {})
    live_safety.record_open_mtm("u", -100, ts_ms=_MTM_NOW-100)
    with pytest.raises(ValueError, match="invalid MTM snapshot"):
        live_safety.record_open_mtm("u", value, ts_ms=stamp)
    assert live_safety.open_mtm_inr("u") is None


@pytest.mark.parametrize("stamp,expected", [(_MTM_NOW-200, -100), (_MTM_NOW, -20)])
def test_delayed_mtm_cannot_replace_newer_observation(monkeypatch, stamp, expected):
    from types import SimpleNamespace
    monkeypatch.setattr(live_safety, "time", SimpleNamespace(time=lambda: _MTM_NOW/1000))
    monkeypatch.setattr(live_safety, "_OPEN_MTM", {})
    live_safety.record_open_mtm("u", -100, ts_ms=_MTM_NOW-100)
    live_safety.record_open_mtm("u", -20, ts_ms=stamp)
    assert live_safety.open_mtm_inr("u") == expected


def test_absent_mtm_is_unknown(monkeypatch):
    monkeypatch.setattr(live_safety, "_OPEN_MTM", {})
    assert live_safety.open_mtm_inr("u") is None


@pytest.mark.parametrize("net,expected", [
    ([], 0.0),
    ([{"quantity": 0}], 0.0),
    ([{"quantity": 75, "unrealised": -400.0, "pnl": -900.0},
      {"quantity": 0, "unrealised": -10000.0},
      {"quantity": -50, "last_price": 110.0, "average_price": 100.0}], -900.0),
    ([{"quantity": 2, "last_price": 110, "average_price": 100, "multiplier": 3}], 60.0),
    ([{"quantity": 2, "last_price": 0, "average_price": 100}], -200.0),
    (None, None), ({}, None), ("", None), ([None], None), ([{}], None),
    ([{"quantity": True, "unrealised": -50}], None),
    ([{"quantity": .5, "unrealised": -50}], None),
    ([{"quantity": "2", "unrealised": -50}], None),
    ([{"quantity": 2**63, "unrealised": -50}], None),
    ([{"quantity": 2, "unrealised": True}], None),
    ([{"quantity": 2, "unrealised": "-50"}], None),
    ([{"quantity": 2, "unrealised": float("nan")}], None),
    ([{"quantity": 2, "unrealised": float("inf")}], None),
    ([{"quantity": 2, "unrealised": 10**400}], None),
    ([{"quantity": 2}], None),
    ([{"quantity": 2, "last_price": 100}], None),
    ([{"quantity": 2, "last_price": -1, "average_price": 100}], None),
    ([{"quantity": 2, "last_price": 100, "average_price": 0}], None),
    ([{"quantity": 2, "last_price": 100, "average_price": 90, "multiplier": 0}], None),
    ([{"quantity": 2, "last_price": 100, "average_price": 90, "multiplier": True}], None),
    ([{"quantity": 2, "last_price": 100, "average_price": 90, "multiplier": float("nan")}], None),
    ([{"quantity": 2, "last_price": 1e308, "average_price": 1}], None),
    ([{"quantity": 2, "unrealised": 1e308}, {"quantity": 2, "unrealised": 1e308}], None),
    ([{"quantity": 2, "unrealised": -500}, {"quantity": 2, "unrealised": "bad"}], None),
])
def test_unrealized_mtm_requires_complete_position_book(net, expected):
    if expected is None:
        with pytest.raises(ValueError):
            live_safety.unrealized_from_net_positions(net)
    else:
        assert live_safety.unrealized_from_net_positions(net) == expected


@pytest.mark.parametrize("raw,strict_api,delay,raises,newer,expected", [
    ({"net": [{"quantity": 1, "unrealised": -55}]}, True, 0, False, False, -55),
    ({"net": []}, True, 0, False, False, 0),
    ({"net": [{"quantity": 1, "unrealised": -55}]}, False, 0, False, False, -55),
    ({}, True, 0, False, False, None),
    (None, True, 0, False, False, None),
    ({"net": None}, True, 0, False, False, None),
    ({"net": {}}, True, 0, False, False, None),
    ({"net": [{}]}, True, 0, False, False, None),
    ({"net": [{"quantity": 2, "unrealised": -500},
              {"quantity": 2, "unrealised": "bad"}]}, True, 0, False, False, None),
    (None, True, 0, True, False, None),
    ({"net": None}, False, 0, False, False, None),
    ({"net": []}, True, 300001, False, False, None),
    ({"net": []}, True, 10, False, True, None),
    (None, True, 10, True, True, None),
    ({"net": []}, True, -10, False, False, None),
])
def test_refresh_open_book_rejects_incomplete_or_stale_evidence(
        monkeypatch, raw, strict_api, delay, raises, newer, expected):
    from types import SimpleNamespace
    clock = SimpleNamespace(ms=_MTM_NOW)
    clock.time = lambda: clock.ms / 1000
    monkeypatch.setattr(live_safety, "time", clock)
    monkeypatch.setattr(live_safety, "_OPEN_MTM", {})
    live_safety.record_open_mtm("u", -100, ts_ms=_MTM_NOW-100)
    flags = []

    async def read():
        clock.ms += delay
        if newer:
            live_safety.record_open_mtm("u", -200, ts_ms=clock.ms)
        if raises:
            raise RuntimeError("failed")
        return raw

    class Strict:
        async def get_positions_raw(self, *, strict=False):
            flags.append(strict)
            return await read()

    class Legacy:
        async def get_positions_raw(self):
            return await read()

    client = Strict() if strict_api else Legacy()
    if expected is None:
        with pytest.raises((ValueError, RuntimeError)):
            asyncio.run(live_safety.refresh_open_book("u", client))
        assert live_safety.open_mtm_inr("u") == (-200 if newer else None)
    else:
        assert asyncio.run(live_safety.refresh_open_book("u", client)) == (expected, raw["net"])
        assert live_safety.open_mtm_inr("u") == expected
    if strict_api:
        assert flags == [True]
