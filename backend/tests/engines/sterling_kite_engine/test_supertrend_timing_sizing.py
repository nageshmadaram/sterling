"""SuperTrend signal timing & sizing: closed-bar authority, bar-close scheduling,
entry TTL, exchange freeze cap, warmup history and the long-only lane label."""
import time as _time
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from app.domain.models import Candle
from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.engines.sterling_kite_engine.lanes import FROZEN_CORE, core_is_frozen
from app.services.kite_engine import scanner as scanner_mod
from app.services.kite_engine import service, signal_board_runtime as sbr, sizing, state
from app.services.kite_engine.scanner import KiteEngineScanner, drop_forming, evaluate_item
from app.services.kite_engine.universe import UniverseItem

_IST = service._IST
_HOUR = 3_600_000
_START = 1_700_000_000_000  # Nov 2023: before the CAS session clamp, so 24h bars stay


def _candles(close_path, *, start_ms: int = _START) -> list[Candle]:
    close = np.asarray(close_path, dtype=float)
    open_ = np.concatenate([[close[0]], close[:-1]])
    return [
        Candle(timestamp_ms=start_ms + i * _HOUR, open=float(open_[i]),
               high=float(max(open_[i], close[i]) + 1.0),
               low=float(min(open_[i], close[i]) - 1.0),
               close=float(close[i]), volume=1.0)
        for i in range(len(close))
    ]


# ── M1: only CLOSED bars are active / fresh / placed ────────────────────────────

def _nfo_chain():
    rows = []
    for strike in range(100, 701, 50):
        for kind, base in (("CE", 7000), ("PE", 8000)):
            rows.append({"name": "ACME", "tradingsymbol": f"ACME99DEC{strike}{kind}",
                         "instrument_type": kind, "strike": strike, "expiry": "2099-12-31",
                         "instrument_token": base + strike, "lot_size": 50})
    return rows


def _forming_fixture():
    """Underlying whose first long transition is its LAST bar; premium already long."""
    cfg = SterlingKiteEngineConfig()
    item = UniverseItem("ACME", "ACME", 100, "NSE", "NFO", is_index=False)
    full = _candles(list(np.linspace(300, 150, 60)) + list(np.linspace(150, 600, 80)))
    longs = [r for r in evaluate_item(None, item, full, cfg) if r.direction == "long"]
    first = min(int(r.timestamp_ms) for r in longs)
    underlying = [c for c in full if c.timestamp_ms <= first]
    premium = _candles(list(np.linspace(260, 140, 40))
                       + list(np.linspace(140, 520, len(underlying) - 40)))
    return cfg, item, underlying, premium


async def _scan(scanner, uid, client, cfg, item, placed, now_s, monkeypatch):
    clock = SimpleNamespace(time=lambda: now_s, monotonic=_time.monotonic)
    monkeypatch.setattr(sbr, "time", clock)
    monkeypatch.setattr(scanner_mod, "time", clock)

    async def place_cb(row, _item):
        placed.append((row.underlying, int(row.timestamp_ms), bool(row.developing)))

    await scanner.scan(uid=uid, client=client, universe=[], nfo_rows=_nfo_chain(), bfo_rows=[],
                       cfg=cfg, moneyness=["ATM"], expiry_types=("monthly",),
                       expiry_types_stocks=("monthly",), confluence_universe=[item],
                       place_cb=place_cb)
    return [r for r in scanner.snapshot(uid).rows if r.source == "confluence"]


@pytest.mark.asyncio
async def test_forming_bar_confluence_is_developing_only_then_fires_once_closed(monkeypatch):
    cfg, item, underlying, premium = _forming_fixture()
    forming_ts = int(underlying[-1].timestamp_ms)

    class FakeClient:
        async def get_candles(self, inst, resolution, limit):
            if inst.zerodha_token == 100:
                return underlying
            return premium if 7000 <= inst.zerodha_token < 8000 else _candles([100.0] * 140)

    calls = []
    real_drop = scanner_mod.drop_forming

    def spy(candles, now_ms=None, **kwargs):
        calls.append(kwargs.get("exchange"))
        return real_drop(candles, now_ms, **kwargs)

    monkeypatch.setattr(scanner_mod, "drop_forming", spy)

    uid = "forming-bar-user"
    placed: list = []
    scanner = KiteEngineScanner()
    # Mid-bar: the last bar opened 30 minutes ago and is still forming.
    rows = await _scan(scanner, uid, FakeClient(), cfg, item, placed,
                       (forming_ts + _HOUR // 2) / 1000, monkeypatch)
    assert placed == []
    assert len(rows) == 1
    preview = rows[0]
    assert preview.developing is True
    assert preview.timestamp_ms == forming_ts
    assert preview.is_fresh is False and preview.is_active is False
    assert all(leg.is_active is False for leg in preview.legs)
    assert preview.direction_policy == "long_only"
    # Previews are never persisted, so a restart cannot restore one.
    cached = state.load_signal_cache(uid)
    assert not any(r.get("developing") for r in (cached[0] if cached else []))
    # The runtime passes the session exchange to every drop_forming it makes.
    assert calls and None not in calls
    # A forming preview can never pass the entry gate either.
    assert service.entry_data_block_reason(preview, exchange="NFO",
                                           buffer_minutes=0) == "developing_bar_signal"

    # The bar closes: the closed-bar pass now owns it, fires once, preview gone.
    rows = await _scan(scanner, uid, FakeClient(), cfg, item, placed,
                       (forming_ts + _HOUR + 5_000) / 1000, monkeypatch)
    assert [r.developing for r in rows] == [False]
    assert rows[0].is_fresh is True and rows[0].is_active is True
    assert placed == [("ACME", forming_ts, False)]


def test_developing_rows_are_not_retained_and_do_not_displace_closed_rows():
    closed = SimpleNamespace(source="confluence", underlying="ACME", option_type="CE",
                             timestamp_ms=_START, developing=False)
    preview = SimpleNamespace(source="confluence", underlying="ACME", option_type="CE",
                              timestamp_ms=_START + _HOUR, developing=True)
    kept = sbr._latest_per_key([closed, preview])
    assert closed in kept and preview in kept
    assert sbr.merge_retained_confluence([], [preview], now_ms=_START + 2 * _HOUR) == []


# ── M3 + H9: bar-close scheduling and entry TTL ─────────────────────────────────

def _ist(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=_IST)


@pytest.mark.parametrize("now,tf,expected", [
    (_ist(2026, 10, 27, 10, 14), 60, 63.0),            # 10:15:03
    (_ist(2026, 10, 27, 10, 15, 1), 60, 2.0),          # still inside the grace window
    (_ist(2026, 10, 27, 10, 15, 4), 60, 3599.0),       # next is 11:15:03
    (_ist(2026, 10, 27, 10, 15, 30), 1, 33.0),         # 1m lane: 10:16:03
    (_ist(2026, 10, 27, 10, 16, 0), 5, 243.0),         # 5m grid from 09:15 → 10:20:03
    (_ist(2026, 10, 27, 14, 20), 60, 55 * 60 + 3.0),   # CAS: session closes 15:15
    (_ist(2026, 7, 1, 15, 20), 60, 603.0),             # pre-CAS: 15:15 bar closes 15:30
    (_ist(2026, 10, 27, 16, 0), 60, (18 * 60 + 15) * 60 + 3.0),  # next day 10:15:03
])
def test_next_bar_close_delay_is_aligned_to_session_bars(now, tf, expected):
    assert service.next_bar_close_delay_s(now, tf) == pytest.approx(expected)


@pytest.mark.parametrize("minutes,ttl", [(1, 90), (3, 180), (5, 300), (15, 600), (60, 600)])
def test_entry_ttl_covers_scan_budget_and_keeps_hourly_cap(minutes, ttl):
    assert service.entry_ttl_seconds(minutes) == ttl


@pytest.mark.parametrize("age_after_close_s,expected", [
    (5, ""), (75, ""), (89, ""), (95, "stale_or_unclosed_signal"),
])
def test_one_minute_signal_is_executable_within_scan_budget(monkeypatch, age_after_close_s, expected):
    now = datetime.fromisoformat("2026-10-07T11:00:30+05:30")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(service, "datetime", Clock)
    monkeypatch.setattr(service.market_hours, "entry_block_reason", lambda **kw: "")
    bar_open = now - timedelta(seconds=60 + age_after_close_s)
    row = SimpleNamespace(source="derivatives", horizon_mode="ultra_scalping",
                          signal_timeframe_minutes=1,
                          timestamp_ms=int(bar_open.timestamp() * 1000))
    assert service.entry_data_block_reason(row, exchange="NFO", buffer_minutes=5) == expected


# ── M2: exchange freeze quantity ────────────────────────────────────────────────

def _size(**kw):
    base = dict(entry_premium=100.0, stop_premium=90.0, lot_size=75,
                available_capital=1e9, risk_pct=5.0, max_lots=500)
    base.update(kw)
    return sizing.size_position(**base)


@pytest.mark.parametrize("underlying,lot,limit", [
    ("NIFTY", 75, 1800), ("NIFTY 50", 75, 1800), ("BANKNIFTY", 35, 900),
    ("NIFTY BANK", 35, 900), ("FINNIFTY", 65, 1800), ("MIDCPNIFTY", 140, 2800),
    ("SENSEX", 20, 1000), ("BANKEX", 30, 900),
])
def test_option_size_never_exceeds_freeze_qty(underlying, lot, limit):
    res = _size(lot_size=lot, underlying=underlying)
    assert not res.blocked
    assert res.qty <= limit and res.lots == limit // lot
    assert res.qty == res.lots * lot
    assert "freeze qty" in res.reason
    assert res.est_risk == pytest.approx(res.risk_per_lot * res.lots)


def test_freeze_cap_leaves_small_sizes_and_unknown_underlyings_alone():
    small = _size(underlying="NIFTY", max_lots=10)
    assert small.lots == 10 and "freeze" not in small.reason
    assert _size(underlying="RELIANCE").lots == 500
    explicit = _size(underlying="RELIANCE", lot_size=500, freeze_qty=5000)
    assert explicit.lots == 10 and explicit.qty == 5000


def test_freeze_cap_blocks_when_one_lot_exceeds_it():
    res = _size(lot_size=100, freeze_qty=50)
    assert res.blocked and res.qty == 0


def test_future_size_is_freeze_capped_too():
    res = sizing.size_future_position(entry_price=25000.0, stop_price=24900.0, lot_size=75,
                                      available_capital=1e12, risk_pct=5.0, max_lots=500,
                                      underlying="NIFTY")
    assert res.qty <= 1800 and res.lots == 24


# ── L4/M7: warmup history and session-close bar ─────────────────────────────────

def test_lookback_covers_three_slowest_periods_without_touching_the_frozen_core():
    cfg = SterlingKiteEngineConfig()
    assert scanner_mod._LOOKBACK_BARS >= 3 * cfg.warmup
    assert cfg.warmup == FROZEN_CORE["warmup_bars"] == 21
    assert core_is_frozen(cfg)


def _bar(ts_ms):
    return Candle(timestamp_ms=ts_ms, open=100.0, high=101.0, low=99.0, close=100.0, volume=1.0)


def test_last_session_bar_closes_at_session_close_only_with_exchange():
    # The 15:15 hourly option bar is truncated at the NFO continuous close (15:40
    # under the CAS policy), not left "forming" until 16:15.
    bar_ts = int(_ist(2026, 10, 27, 15, 15).timestamp() * 1000)
    after_close = int(_ist(2026, 10, 27, 15, 41).timestamp() * 1000)
    before_close = int(_ist(2026, 10, 27, 15, 39).timestamp() * 1000)
    assert drop_forming([_bar(bar_ts)], after_close) == []  # no exchange → forming
    assert len(drop_forming([_bar(bar_ts)], after_close, exchange="NFO")) == 1
    assert drop_forming([_bar(bar_ts)], before_close, exchange="NFO") == []


# ── M6: long-only surfaced, not changed ─────────────────────────────────────────

def test_spot_rows_carry_long_only_policy_and_no_short_entries():
    cfg = SterlingKiteEngineConfig()
    item = UniverseItem("ACME", "ACME", 100, "NSE", "NFO", is_index=False)
    path = list(np.linspace(300, 150, 60)) + list(np.linspace(150, 600, 60)) + list(np.linspace(600, 200, 60))
    rows = evaluate_item(None, item, _candles(path), cfg)
    assert rows and all(r.direction == "long" and r.option_type == "CE" for r in rows)
    assert all(r.direction_policy == "long_only" for r in rows)
