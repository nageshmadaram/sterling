"""Go-live QA 1 Nov 2026, PR 3 (risk and session rules).

H10  a carried position must not read as a drawdown on day 2 (equity fed to the breaker)
M9   readiness reports the single effective limit and what sets it
M10  SuperTrend session-bound lanes respect the 15:00 intraday entry cutoff
M12  a scan pass that saw a signal inside its TTL can still place it when running late
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.engines.sterling_kite_engine.schemas import EngineConfigModel
from app.services import live_safety, shared_risk
from app.services.kite_engine import service, state

_IST = service._IST
_EFF = "qa20261101-eff"   # per-uid daily-loss overrides outlive reset_all_for_tests


@pytest.fixture(autouse=True)
def _clean():
    live_safety.reset_all_for_tests()
    yield
    live_safety.clear_daily_loss(_EFF)
    live_safety.reset_all_for_tests()


# ── H10: carried positions and account equity ────────────────────────────────

class _Broker:
    def __init__(self, opening, net):
        self.opening, self.net = opening, net

    async def get_margins(self, seg=None):
        return {"available": {"opening_balance": self.opening, "intraday_payin": 0.0,
                              "live_balance": 1.0}, "utilised": {"payout": 0.0}}

    async def get_positions_raw(self):
        return {"net": self.net}


def _equity(monkeypatch, opening, net, realized=0.0):
    monkeypatch.setattr(state, "daily_realized_pnl", lambda uid: realized)
    return asyncio.run(service.account_equity_inr(_Broker(opening, net), "u"))


def _row(sym, qty, ovn, avg, close, ltp, exchange="NFO", realised=0.0):
    unreal = (ltp - avg) * qty
    pnl = realised + unreal
    # Kite m2m references the carried leg to the previous close, day legs to their price.
    m2m = pnl + (avg - close) * ovn
    return {"tradingsymbol": sym, "exchange": exchange, "quantity": qty,
            "overnight_quantity": ovn, "multiplier": 1, "average_price": avg,
            "close_price": close, "last_price": ltp, "unrealised": unreal,
            "realised": realised, "pnl": pnl, "m2m": m2m}


def test_flat_overnight_option_carry_is_flat_equity(monkeypatch):
    # Day 1: ₹5L account buys 250 x ₹200 = ₹50k premium. Day-1 equity reads ₹5L.
    day1, src1 = _equity(monkeypatch, 500_000.0,
                         [_row("NIFTY26NOV24000CE", 250, 0, 200.0, 0.0, 200.0)])
    assert day1 == pytest.approx(500_000.0) and "+carried" not in src1
    # Day 2: the premium has left the opening balance; price unchanged.
    day2, src2 = _equity(monkeypatch, 450_000.0,
                         [_row("NIFTY26NOV24000CE", 250, 250, 200.0, 200.0, 200.0)])
    assert day2 == pytest.approx(500_000.0)
    assert src2.endswith("+carried")


def test_carry_marks_against_previous_close_and_buy_price(monkeypatch):
    # Bought at 200, closed yesterday at 220, trading at 230 now: equity is cash + value.
    eq, _ = _equity(monkeypatch, 450_000.0,
                    [_row("NIFTY26NOV24000CE", 250, 250, 200.0, 220.0, 230.0)])
    assert eq == pytest.approx(450_000.0 + 250 * 230.0)


def test_carry_when_broker_average_is_previous_close(monkeypatch):
    # Some books report a carried F&O leg at the previous close: m2m == pnl then.
    row = _row("NIFTY26NOV24000CE", 250, 250, 220.0, 220.0, 230.0)
    eq, _ = _equity(monkeypatch, 450_000.0, [row])
    assert eq == pytest.approx(450_000.0 + 250 * 230.0)


def test_carried_short_option_counts_its_liability(monkeypatch):
    # Sold 100 x ₹50 yesterday: the credit is in the opening balance; liability at LTP 40.
    eq, _ = _equity(monkeypatch, 505_000.0,
                    [_row("NIFTY26NOV24000PE", -100, -100, 50.0, 45.0, 40.0)])
    assert eq == pytest.approx(505_000.0 - 100 * 40.0)


def test_carried_future_does_not_double_count_settled_mtm(monkeypatch):
    # Long 75 FUT at 24,000; yesterday's settlement at 24,100 is already in cash.
    eq, _ = _equity(monkeypatch, 507_500.0,
                    [_row("NIFTY26NOVFUT", 75, 75, 24_000.0, 24_100.0, 24_150.0)])
    assert eq == pytest.approx(507_500.0 + 75 * 50.0)


def test_carried_option_closed_today(monkeypatch):
    # Carried 250 bought at 200, sold today at 210: the engine books +2,500 realized.
    row = _row("NIFTY26NOV24000CE", 0, 250, 200.0, 205.0, 210.0, realised=2_500.0)
    row["unrealised"] = 0.0
    row["pnl"] = 2_500.0
    row["m2m"] = 250 * (210.0 - 205.0)
    eq, _ = _equity(monkeypatch, 450_000.0, [row], realized=2_500.0)
    assert eq == pytest.approx(450_000.0 + 250 * 210.0)


def test_no_previous_close_adds_nothing(monkeypatch):
    # The simulator reports close_price 0 (and its opening balance is fixed capital).
    eq, src = _equity(monkeypatch, 500_000.0,
                      [_row("NIFTY26NOV24000CE", 250, 250, 200.0, 0.0, 210.0)])
    assert eq == pytest.approx(500_000.0 + 2_500.0) and "+carried" not in src


def test_commodity_rows_are_not_in_equity_segment(monkeypatch):
    eq, _ = _equity(monkeypatch, 450_000.0,
                    [_row("CRUDEOIL26NOV6000CE", 100, 100, 200.0, 200.0, 200.0, exchange="MCX")])
    assert eq == pytest.approx(450_000.0)


# ── M10: 15:00 intraday entry cutoff for SuperTrend ──────────────────────────

def _clock(monkeypatch, now):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now
    monkeypatch.setattr(service, "datetime", Clock)
    monkeypatch.setattr(service.market_hours, "entry_block_reason", lambda **kw: "")


def _row_at(mode, tf, bar_open):
    return SimpleNamespace(source="derivatives", horizon_mode=mode, signal_timeframe_minutes=tf,
                           timestamp_ms=int(bar_open.timestamp() * 1000))


@pytest.mark.parametrize("mode,tf,bar_open,now,expected", [
    ("intraday", 5, (14, 50), (14, 55, 5), ""),
    ("intraday", 5, (14, 55), (15, 0, 5), "intraday_entry_cutoff"),
    ("scalping", 1, (14, 59), (15, 0, 10), "intraday_entry_cutoff"),
    ("ultra_scalping", 1, (14, 58), (14, 59, 10), ""),
    ("swing", 60, (14, 15), (15, 15, 10), ""),          # carry lanes keep only the buffer
    ("overnight", 30, (14, 45), (15, 15, 10), ""),
])
def test_session_bound_lanes_stop_entries_at_1500(monkeypatch, mode, tf, bar_open, now, expected):
    day = (2026, 10, 27)
    _clock(monkeypatch, datetime(*day, *now, tzinfo=_IST))
    row = _row_at(mode, tf, datetime(*day, *bar_open, tzinfo=_IST))
    assert service.entry_data_block_reason(row, exchange="NFO", buffer_minutes=0) == expected


def test_cutoff_reason_has_a_journal_narrative():
    from app.services import trade_journal_narrative as tjn
    codes = [code for pattern, code in tjn._SKIP_PATTERNS if pattern == r"intraday_entry_cutoff"]
    assert codes == ["intraday_entry_cutoff"]


# ── M12: late scan pass keeps a signal it saw in time ────────────────────────

@pytest.mark.parametrize("minutes,budget", [(1, 90), (3, 180), (5, 180), (60, 180)])
def test_scan_pass_budget(minutes, budget):
    assert service.scan_pass_budget_seconds(minutes) == budget
    assert service.entry_ttl_seconds(minutes) >= service.ENTRY_TTL_MIN_S


@pytest.mark.parametrize("started_after_close_s,placed_after_close_s,expected", [
    (5, 650, ""),                              # pass began on time, placed late: kept
    (590, 770, ""),                            # began at the edge, inside the budget
    (5, 790, "stale_or_unclosed_signal"),      # past TTL + budget
    (605, 610, "stale_or_unclosed_signal"),    # pass began after the TTL
])
def test_hourly_signal_ttl_measured_from_scan_start(monkeypatch, started_after_close_s,
                                                    placed_after_close_s, expected):
    bar_close = datetime(2026, 10, 27, 11, 15, tzinfo=_IST)
    _clock(monkeypatch, bar_close + timedelta(seconds=placed_after_close_s))
    row = _row_at("swing", 60, bar_close - timedelta(hours=1))
    started = bar_close + timedelta(seconds=started_after_close_s)
    assert service.entry_data_block_reason(row, exchange="NFO", buffer_minutes=0,
                                           scan_started_at=started) == expected


def test_manual_path_keeps_plain_ttl(monkeypatch):
    bar_close = datetime(2026, 10, 27, 11, 15, tzinfo=_IST)
    _clock(monkeypatch, bar_close + timedelta(seconds=650))
    row = _row_at("swing", 60, bar_close - timedelta(hours=1))
    assert service.entry_data_block_reason(row, exchange="NFO",
                                           buffer_minutes=0) == "stale_or_unclosed_signal"


def test_place_cb_stamps_its_pass_start_at_creation(monkeypatch):
    t0 = datetime(2026, 10, 27, 11, 15, 5, tzinfo=_IST)
    _clock(monkeypatch, t0)
    cb = service._make_place_cb(object(), "u")

    def stamps(fn, depth=0):
        found = []
        for c in fn.__closure__ or ():
            v = c.cell_contents
            if isinstance(v, datetime):
                found.append(v)
            elif callable(v) and getattr(v, "__closure__", None) and depth < 3:
                found += stamps(v, depth + 1)
        return found
    assert t0 in stamps(cb)  # `_serialized` wraps `_cb`, which closes over the pass start


# ── M9: one effective limit ──────────────────────────────────────────────────

def _cfg(**kw):
    base = dict(max_lots=10, risk_pct=1.0, max_daily_loss_pct=2.0, risk_sizing=True)
    base.update(kw)
    return EngineConfigModel(**base)


def test_effective_limits_live_pick_the_tightest(monkeypatch):
    monkeypatch.setattr(shared_risk, "selected", lambda uid, strategy: None)
    for name in ("STERLING_LIVE_MINIMUM_MAX_LOTS", "STERLING_LIVE_MINIMUM_DAILY_LOSS_INR"):
        monkeypatch.delenv(name, raising=False)
    eff = service.effective_entry_limits(_EFF, _cfg(), 200_000.0, is_live=True)
    assert eff["lots"]["value"] == 1
    assert eff["lots"]["binding"][0].startswith("live day-one envelope")
    # 2% of ₹2L = ₹4,000; account halt (shipped -₹1,500) binds, envelope derives from it.
    assert eff["daily_loss_inr"]["value"] == pytest.approx(1_500.0)
    assert "account daily-loss hard halt" in eff["daily_loss_inr"]["binding"]
    assert eff["risk_per_trade_inr"]["value"] == pytest.approx(2_000.0)
    assert eff["summary"].startswith("Binding now: 1 lot(s) per entry")
    assert "-₹1,500" in eff["summary"]


def test_effective_limits_strategy_binds_when_tighter(monkeypatch):
    monkeypatch.setattr(shared_risk, "selected", lambda uid, strategy: None)
    live_safety.configure_daily_loss(
        live_safety.DailyLossConfig(enabled=True, soft_warn_inr=-15_000.0, hard_halt_inr=-20_000.0),
        uid=_EFF)
    eff = service.effective_entry_limits(_EFF, _cfg(max_lots=3), 200_000.0, is_live=False)
    assert eff["lots"] == {"value": 3, "binding": ["strategy max_lots"],
                           "candidates": [{"source": "strategy max_lots", "value": 3}]}
    assert eff["daily_loss_inr"]["value"] == pytest.approx(4_000.0)
    assert eff["daily_loss_inr"]["binding"] == ["strategy max_daily_loss_pct 2%"]


def test_effective_limits_no_placeholder_without_capital(monkeypatch):
    monkeypatch.setattr(shared_risk, "selected", lambda uid, strategy: None)
    _admin_switches_daily_loss_off_today(_EFF)
    eff = service.effective_entry_limits(_EFF, _cfg(), 0.0, is_live=False)
    strat = eff["daily_loss_inr"]["candidates"][0]
    assert strat["value"] is None and "capital unreadable" in strat["source"]
    assert eff["daily_loss_inr"]["value"] is None and eff["risk_per_trade_inr"] is None
    assert "shown once Zerodha funds are readable" in eff["summary"]


def test_effective_limits_shared_rupee_limits(monkeypatch):
    shared = SimpleNamespace(max_daily_loss_inr=900.0, per_trade_risk_inr=500.0,
                             allocation_inr=None)
    monkeypatch.setattr(shared_risk, "selected", lambda uid, strategy: shared)
    eff = service.effective_entry_limits(_EFF, _cfg(), 200_000.0, is_live=False)
    assert eff["daily_loss_inr"]["value"] == pytest.approx(900.0)
    assert eff["daily_loss_inr"]["binding"] == ["shared risk max daily loss"]
    assert eff["risk_per_trade_inr"]["value"] == pytest.approx(500.0)
    assert eff["risk_per_trade_inr"]["source"] == "shared risk per-trade limit"


def _admin_switches_daily_loss_off_today(uid):
    """Only the administrator can switch a user's breaker off, and only until the end of the day."""
    import json as _json, time as _time
    from app.services import db as _db
    _db.set_config(f"daily_loss_ceiling_{uid}", _json.dumps({
        "enabled": True, "soft_warn_inr": -1000.0, "hard_halt_inr": -1500.0, "flatten_on_breach": False,
        "disabled_until_ms": int(_time.time() * 1000) + 3_600_000}))
