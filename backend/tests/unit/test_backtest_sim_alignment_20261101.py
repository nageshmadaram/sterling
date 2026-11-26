"""QA 2026-11-01 PR 6: lot sizes (H7), shared STT (H12), UI backtest fill/charges/label
(H13) and replay hydration bounds/progress (M19)."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from app.engines.backtest import unified_engine as ue
from app.schemas.backtest import UnifiedBacktestRequest
from app.services import lot_sizes, snapback_costs_v2 as v2
from app.services.kite_engine import backtest as bt
from app.services.simulation import charges


def _ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("Asia/Kolkata")).timestamp() * 1000)


# ── H7: lot sizes ────────────────────────────────────────────────────────────
def test_current_index_lot_sizes_are_not_the_stale_literals():
    assert lot_sizes.dated_lot_size("NIFTY 50", date(2026, 11, 1)) == (65, lot_sizes.SOURCE_TABLE)
    assert lot_sizes.dated_lot_size("NIFTY BANK", date(2026, 11, 1))[0] == 35
    assert lot_sizes.dated_lot_size("SENSEX", date(2026, 11, 1))[0] == 20


def test_lot_size_is_by_contract_date():
    assert lot_sizes.dated_lot_size("NIFTY", date(2025, 6, 2))[0] == 75
    assert lot_sizes.dated_lot_size("NIFTY", date(2024, 6, 3))[0] == 25
    size, src = lot_sizes.dated_lot_size("NIFTY", date(2020, 1, 1))
    assert src == lot_sizes.SOURCE_TABLE_PRE and size == 25


def test_master_wins_for_current_dates_table_for_past():
    master = {"NIFTY": 70}
    assert lot_sizes.resolve_lot_size("NSE:NIFTY 50", date(2026, 11, 1), master=master) == (70, "instruments")
    assert lot_sizes.resolve_lot_size("NIFTY", date(2025, 1, 6), master=master) == (75, "dated_table")
    assert lot_sizes.resolve_lot_size("RELIANCE", date(2024, 1, 1), master={"RELIANCE": 500}) == (500, "instruments")
    assert lot_sizes.resolve_lot_size("NIFTY", None, master=master, override=10) == (10, "override")


def test_unknown_symbol_has_no_guessed_default():
    assert lot_sizes.resolve_lot_size("SOMESTOCK", date(2026, 11, 1)) == (None, "")
    with pytest.raises(ue.LotSizeUnavailable):
        ue._resolve_lot_size("SOMESTOCK")


def test_replay_lot_size_uses_date_and_never_old_literals():
    from app.services import simulation as sim
    sim.reset_lot_sizes()
    assert sim._lot_size("NIFTY", "2026-10-30") == 65
    assert sim._lot_size("NIFTY", _ms("2025-03-03T10:00:00")) == 75
    assert sim._lot_size("BANKNIFTY") == 35
    assert sim._lot_size("UNLISTEDCO", "2026-10-30") == 1


# ── H12: shared, dated STT ──────────────────────────────────────────────────
def test_futures_stt_tracks_april_2026_revision_from_shared_schedule():
    assert charges.stt_sell_rate(charges.KIND_FUTURE, date(2026, 4, 1)) == v2.STT_SELL_FUTURES == 0.0005
    assert charges.stt_sell_rate(charges.KIND_FUTURE, date(2026, 3, 31)) == 0.0002
    assert charges.stt_sell_rate(charges.KIND_OPTION, date(2026, 4, 1)) == v2.STT_SELL_OPTIONS


def test_futures_costs_charge_current_stt():
    costs = bt.FuturesCosts(slippage_pct=0.0)
    before = costs.round_trip(25000, 25000, 65, exit_ms=_ms("2026-03-31T15:00:00"))
    after = costs.round_trip(25000, 25000, 65, exit_ms=_ms("2026-04-01T15:00:00"))
    # Only STT changes across the date: 25000*65*(0.0005-0.0002)
    assert after - before == pytest.approx(25000 * 65 * 0.0003, rel=1e-9)


# ── H13: next-bar-open fill, shared rates, labelled model ───────────────────
def _candles(n=160, seed=7, start="2026-05-04 09:15:00"):
    rng = np.random.default_rng(seed)
    ts = pd.date_range(start, periods=n, freq="5min")
    px, out = 24500.0, []
    for i in range(n):
        o = px
        px = px * (1 + rng.normal(0.0, 0.002))
        opening = o + 3.0
        h = max(opening, px) + abs(rng.normal(0, 8))
        l = min(opening, px) - abs(rng.normal(0, 8))
        out.append({"timestamp": ts[i].isoformat(), "open": round(opening, 2), "high": round(h, 2),
                    "low": round(l, 2), "close": round(px, 2), "volume": 1000.0})
    return out


def _force_signals(monkeypatch, n, long_at):
    def fake(df, strategy, params):
        longs = pd.Series(False, index=df.index)
        shorts = pd.Series(False, index=df.index)
        for i in long_at:
            longs.iloc[i] = True
        return longs, shorts
    monkeypatch.setattr(ue, "generate_strategy_signals", fake)


def test_entry_fills_at_next_bar_open_not_signal_close(monkeypatch):
    candles = _candles()
    _force_signals(monkeypatch, len(candles), [20])
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50", contract_type="futures",
                                 slippage_points=0.0, num_lots=1, starting_capital=2_000_000.0)
    res = ue.run_unified_backtest(candles, req)
    assert res.trades, "expected the forced signal to trade"
    t = res.trades[0]
    assert t.entry_time == pd.Timestamp(candles[21]["timestamp"]).isoformat()
    assert t.entry_price == pytest.approx(candles[21]["open"])
    assert t.entry_price != pytest.approx(candles[20]["close"])
    assert t.qty == 65 and res.lot_size == 65
    assert res.pricing_model == "underlying_points"
    assert any("next bar" in n for n in res.model_notes)
    assert any("NOT the live SuperTrend" in n for n in res.model_notes)


def test_underfunded_futures_signal_counts_as_funding_rejection(monkeypatch):
    candles = _candles()
    _force_signals(monkeypatch, len(candles), [20])
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50", contract_type="futures",
                                 slippage_points=0.0, num_lots=1, starting_capital=100_000.0)
    res = ue.run_unified_backtest(candles, req)
    assert res.trades == []
    assert res.funding_rejections == 1
    assert res.ending_capital == req.starting_capital


def test_signal_on_last_bar_never_fills(monkeypatch):
    candles = _candles(n=40)
    _force_signals(monkeypatch, len(candles), [39])
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50", starting_capital=2_000_000.0)
    res = ue.run_unified_backtest(candles, req)
    assert res.trades == []
    assert res.funding_rejections == 0


def test_options_results_are_labelled_modelled_and_use_shared_stt(monkeypatch):
    candles = _candles()
    _force_signals(monkeypatch, len(candles), [20])
    req = UnifiedBacktestRequest(strategy="supertrend", symbol="NIFTY 50", contract_type="options_atm")
    res = ue.run_unified_backtest(candles, req)
    assert res.pricing_model == "modelled_premium"
    assert any(n.startswith("MODELLED PREMIUM") for n in res.model_notes)
    # Option charges: STT is 0.15% of exit premium after 2026-04-01.
    c = ue._option_charges(100.0, 100.0, 65, brokerage_per_order=20.0, exit_day=date(2026, 5, 4), bse=False)
    c_old = ue._option_charges(100.0, 100.0, 65, brokerage_per_order=20.0, exit_day=date(2026, 3, 2), bse=False)
    assert c - c_old == pytest.approx(100 * 65 * 0.0005, abs=0.011)


def test_unknown_symbol_without_override_is_refused(monkeypatch):
    candles = _candles()
    with pytest.raises(ue.LotSizeUnavailable):
        ue.run_unified_backtest(candles, UnifiedBacktestRequest(strategy="supertrend", symbol="NOTAREALCO"))
    res = ue.run_unified_backtest(candles, UnifiedBacktestRequest(strategy="supertrend", symbol="NOTAREALCO",
                                                                    lot_size=100))
    assert res.lot_size == 100


# ── M19: hydration lookback and monotonic progress ──────────────────────────
def test_daily_lookback_is_sized_from_warmup_not_fixed_1500_days():
    from app.services import simulation as sim
    days = sim._daily_lookback_days(80)
    assert 100 <= days <= 160
    assert sim._daily_lookback_days(312) < 1500


def test_hydration_progress_never_restarts_across_passes():
    from app.services import simulation as sim
    msgs = []
    prog = sim._HydrationProgress(3, 2, msgs.append)
    five, daily = prog.reporter("5m"), prog.reporter("daily")
    five("A", 3, 3)
    daily("A", 1, 3)
    daily("C", 3, 3)
    counts = [m.split("(")[1].split(")")[0] for m in msgs]
    assert counts == ["3/6", "4/6", "6/6"]
