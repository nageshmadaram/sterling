"""Go-live QA 1 Nov 2026, "signals and board" findings H2, H3, M2, M5, M7 (backend side)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.engines.sterling_kite_engine.config import SterlingKiteEngineConfig
from app.engines.sterling_kite_engine.schemas import (
    DEFAULT_MAX_SPREAD_PCT, DEFAULT_MIN_OI, AlignmentChip, EngineConfigModel,
    EngineSignalRow, OptionLeg, liquidity_thresholds,
)
from app.services.kite_engine import service
from app.services.kite_engine.scanner import (
    KiteEngineScanner, _stamp_leg_premium_stops, evaluate_derivative_contract, liquid_contracts,
)
from app.services.kite_engine.strikes import OptionPick
from app.services.kite_engine.ticks import floor_to_tick, round_to_tick
from app.services.kite_engine.universe import UniverseItem
from tests.engines.sterling_kite_engine.test_scanner import (
    _candles, _fresh_long_path, _trim_to_transition,
)

_IST = timezone(timedelta(hours=5, minutes=30))


def _on_tick(v: float) -> bool:
    return abs(round(v / 0.05) * 0.05 - v) < 1e-9


def _future(days: int) -> str:
    return (datetime.now(_IST).date() + timedelta(days=days)).isoformat()


# ── H3: liquidity defaults ──────────────────────────────────────────────────────

def test_liquidity_floors_are_on_by_default():
    cfg = EngineConfigModel()
    assert cfg.max_spread_pct == DEFAULT_MAX_SPREAD_PCT == 5.0
    assert cfg.min_oi == DEFAULT_MIN_OI == 500


def test_stored_null_liquidity_reads_as_the_default():
    # Every config saved before this release carries explicit nulls.
    stored = EngineConfigModel().model_dump()
    stored.update(max_spread_pct=None, min_oi=None)
    import json
    cfg = EngineConfigModel.model_validate_json(json.dumps(stored))
    assert cfg.max_spread_pct == DEFAULT_MAX_SPREAD_PCT
    assert cfg.min_oi == DEFAULT_MIN_OI


def test_zero_is_the_explicit_off_and_survives_a_round_trip():
    cfg = EngineConfigModel(max_spread_pct=0, min_oi=0)
    again = EngineConfigModel.model_validate_json(cfg.model_dump_json())
    assert (again.max_spread_pct, again.min_oi) == (0.0, 0)
    assert liquidity_thresholds(again.max_spread_pct, again.min_oi) == (None, None)
    assert liquidity_thresholds(3.0, 1000) == (3.0, 1000)


def test_production_preset_keeps_its_own_floors():
    cfg = EngineConfigModel.production()
    assert (cfg.max_spread_pct, cfg.min_oi) == (5.0, 100)


def _pick(sym: str, typ: str = "CE") -> OptionPick:
    return OptionPick(option_symbol=sym, option_type=typ, strike=100.0, expiry=_future(10), dte=10,
                      lot_size=75, token=1)


def _book(bid, ask, oi):
    return {"last_price": (bid + ask) / 2, "oi": oi,
            "depth": {"buy": [{"price": bid}], "sell": [{"price": ask}]}}


@pytest.mark.asyncio
async def test_liquid_contracts_drops_wide_and_thin_contracts():
    class Q:
        async def get_quote(self, keys):
            return {"NFO:GOOD": _book(99.5, 100.5, 10_000),
                    "NFO:WIDE": _book(90.0, 110.0, 10_000),
                    "NFO:THIN": _book(99.5, 100.5, 10)}
    contracts = [("ATM", _pick("GOOD")), ("OTM1", _pick("WIDE")), ("ITM1", _pick("THIN"))]
    keep, dropped = await liquid_contracts(Q(), "NFO", contracts, max_spread_pct=5.0, min_oi=500)
    assert [p.option_symbol for _, p in keep] == ["GOOD"]
    assert {sym for sym, _ in dropped} == {"WIDE", "THIN"}


@pytest.mark.asyncio
async def test_liquid_contracts_fails_open_for_display_and_honours_off():
    class Boom:
        async def get_quote(self, keys):
            raise RuntimeError("quote down")
    contracts = [("ATM", _pick("A"))]
    keep, dropped = await liquid_contracts(Boom(), "NFO", contracts, max_spread_pct=5.0, min_oi=500)
    assert keep == contracts and dropped == []

    class Wide:
        async def get_quote(self, keys):
            return {"NFO:A": _book(50.0, 150.0, 1)}
    keep, dropped = await liquid_contracts(Wide(), "NFO", contracts, max_spread_pct=0, min_oi=0)
    assert keep == contracts and dropped == []


def _deriv_nfo():
    return [
        {"name": "NIFTY", "tradingsymbol": "NIFTY25JUN100CE", "instrument_type": "CE",
         "strike": 100, "expiry": "2099-01-01", "instrument_token": 7001, "lot_size": 75},
        {"name": "NIFTY", "tradingsymbol": "NIFTY25JUN100PE", "instrument_type": "PE",
         "strike": 100, "expiry": "2099-01-01", "instrument_token": 7002, "lot_size": 75},
    ]


@pytest.mark.asyncio
async def test_derivatives_board_skips_illiquid_contracts():
    fired = _trim_to_transition(_candles(_fresh_long_path()), SterlingKiteEngineConfig(), "long")

    class FakeClient:
        charted = []

        async def get_candles(self, inst, resolution, limit):
            if inst.zerodha_token == 100:
                return _candles([100.0] * 40)
            self.charted.append(inst.zerodha_token)
            return fired

        async def get_quote(self, keys):
            # The CE has no two-sided market at all (a far weekly with a stale print).
            return {k: {"last_price": 5.0, "oi": 0, "depth": {"buy": [{}], "sell": [{}]}} for k in keys}

    client = FakeClient()
    deriv = [UniverseItem("NIFTY 50", "NIFTY", 100, "INDICES", "NFO", is_index=True)]
    sc = KiteEngineScanner()
    await sc.scan(uid="liq1", client=client, universe=[], nfo_rows=_deriv_nfo(), bfo_rows=[],
                  cfg=SterlingKiteEngineConfig(), moneyness=["ATM"], deriv_universe=deriv,
                  max_spread_pct=5.0, min_oi=500)
    snap = sc.snapshot("liq1")
    assert snap.rows == []
    assert client.charted == []          # not even fetched
    assert snap.diag.deriv_illiquid == 1  # the CE (the PE is skipped on a long-only lane)


# ── M5: long-only lane does not scan puts ───────────────────────────────────────

@pytest.mark.asyncio
async def test_long_only_lane_skips_pe_contracts():
    fired = _trim_to_transition(_candles(_fresh_long_path()), SterlingKiteEngineConfig(), "long")

    class FakeClient:
        async def get_candles(self, inst, resolution, limit):
            if inst.zerodha_token == 100:
                return _candles([100.0] * 40)
            return fired  # both premiums fire: only the CE may be scanned

    deriv = [UniverseItem("NIFTY 50", "NIFTY", 100, "INDICES", "NFO", is_index=True)]
    sc = KiteEngineScanner()
    await sc.scan(uid="lo1", client=FakeClient(), universe=[], nfo_rows=_deriv_nfo(), bfo_rows=[],
                  cfg=SterlingKiteEngineConfig(), moneyness=["ATM"], deriv_universe=deriv)
    snap = sc.snapshot("lo1")
    assert snap.scanned_contract_symbols == {"NIFTY25JUN100CE"}
    assert snap.diag.deriv_resolved == 1
    assert [r.option_type for r in snap.rows] == ["CE"]
    assert snap.rows[0].direction_policy == "long_only"


# ── M2: premium levels on the 0.05 tick ─────────────────────────────────────────

def test_tick_helpers():
    assert floor_to_tick(1326.52) == 1326.50
    assert floor_to_tick(101.77) == 101.75
    assert floor_to_tick(12.05) == 12.05
    assert round_to_tick(41.29) == 41.30
    assert floor_to_tick(None) is None
    assert floor_to_tick(0.0) == 0.0


def test_derivative_contract_levels_are_floored_to_tick():
    path = [p + 0.0137 * i for i, p in enumerate(_fresh_long_path())]  # off-tick closes
    candles = _trim_to_transition(_candles(path), SterlingKiteEngineConfig(), "long")
    item = UniverseItem("NIFTY 50", "NIFTY", 100, "INDICES", "NFO", is_index=True)
    pick = OptionPick(option_symbol="NIFTY25JUN100CE", option_type="CE", strike=100.0,
                      expiry="2099-01-01", dte=30, lot_size=75, token=7001)
    rows = evaluate_derivative_contract(item, "ATM", pick, candles, SterlingKiteEngineConfig())
    assert rows
    for r in rows:
        leg = r.legs[0]
        for v in (leg.premium_sl, leg.entry_sl, r.stop_loss, r.entry_sl):
            assert v is not None and _on_tick(v), v


def test_spot_leg_premium_stops_are_on_tick_and_record_signal_delta():
    row = EngineSignalRow(
        underlying="INFY", token=1, exchange="NFO", regime="BULL",
        alignment=AlignmentChip(fast=1, mid=1, slow=1), direction="long", option_type="CE",
        spot=1210.0, stop_loss=1187.37, entry_sl=1181.11, score=85.0,
        timestamp_ms=int(datetime.now(_IST).timestamp() * 1000), is_active=True,
        legs=[OptionLeg(moneyness="OTM1", option_type="CE", option_symbol="INFY25NOV1220CE",
                        strike=1220.0, expiry=_future(20), lot_size=400, premium_spot=25.45)])
    leg = row.legs[0]
    _stamp_leg_premium_stops(row, leg)
    assert leg.premium_sl is not None and _on_tick(leg.premium_sl) and leg.premium_sl < 25.45
    assert leg.entry_sl is not None and _on_tick(leg.entry_sl)
    assert leg.signal_delta is not None and 0 < leg.signal_delta < 1


@pytest.mark.asyncio
async def test_resolved_premium_stop_is_a_valid_trigger():
    class C:
        async def get_ltp(self, keys):
            return {k: {"last_price": 101.85} for k in keys}
    entry, stop, _delta = await service._resolve_premium_stop(
        C(), exch="NFO", symbol="NIFTY25JUN24000CE", strike=24000, expiry=_future(10),
        option_type="CE", spot=24010.0, trail_level=23893.0)
    assert entry == 101.85
    assert 0 < stop < entry and _on_tick(stop)


@pytest.mark.usefixtures("allow_live_execution", "execution_policy_open_session")
@pytest.mark.asyncio
async def test_paper_stock_option_limit_is_on_tick(monkeypatch):
    from app.services.kite_engine import state
    from tests.engines.sterling_kite_engine.canonical_double import CanonicalBrokerDouble
    from tests.supertrend_evidence import observed_callback

    state.reset("tick1")
    # The session/TTL gate is wall-clock dependent; this test is about the limit price.
    monkeypatch.setattr(service, "entry_data_block_reason", lambda *a, **kw: "")
    placed = []

    class C(CanonicalBrokerDouble):
        _is_paper = True

        async def get_margins(self, *a):
            return {"available": {"live_balance": 1_000_000}}

        async def place_order_option(self, sym, side, size, **kw):
            placed.append(kw)
            return {"order_id": "O-" + sym}

        async def get_ltp(self, keys):
            return {k: {"last_price": 101.75} for k in keys}

    cb = service._make_place_cb(C(), "tick1")
    row = EngineSignalRow(
        is_active=True, underlying="RELIANCE", token=111, exchange="NFO", regime="BULL",
        alignment=AlignmentChip(fast=1, mid=1, slow=1), direction="long", option_type="CE",
        legs=[OptionLeg(is_active=True, moneyness="ATM", option_type="CE",
                        option_symbol="RELIANCE25JUN3000CE", strike=3000, expiry=_future(30),
                        lot_size=250)],
        spot=3010.0, stop_loss=2950.0, score=85.0, timestamp_ms=1000)
    await observed_callback("tick1", cb, row, None)
    assert placed, [e.message for e in state.activity("tick1")]
    limit = placed[0].get("limit_price") or placed[0].get("price")
    # 101.75 × 1.003 = 102.055 → 102.05 (round(…, 2) gave 102.06, off the tick).
    assert limit == pytest.approx(102.05)


# ── H2: which contract auto-entry would buy ─────────────────────────────────────

def _spot_row(**kw):
    legs = [OptionLeg(moneyness=m, option_type="CE", option_symbol=f"NIFTY{s}CE", strike=float(s),
                      expiry=_future(20), lot_size=75, is_active=True)
            for m, s in (("ITM1", 23950), ("ATM", 24000), ("OTM1", 24050))]
    base = dict(underlying="NIFTY 50", token=1, exchange="NFO", regime="BULL",
                alignment=AlignmentChip(fast=1, mid=1, slow=1), direction="long",
                option_type="CE", spot=24010.0, stop_loss=23900.0, score=85.0,
                timestamp_ms=1000, is_active=True, legs=legs)
    base.update(kw)
    return EngineSignalRow(**base)


def test_algo_pick_marks_the_leg_auto_entry_buys():
    row = _spot_row()
    [out] = service.annotate_algo_picks([row], EngineConfigModel())
    picks = {leg.option_symbol: leg.algo_pick for leg in out.legs}
    assert picks == {"NIFTY23950CE": False, "NIFTY24000CE": True, "NIFTY24050CE": False}
    assert "NIFTY24000CE" in (out.algo_pick_note or "")
    # Never mutates the scanner's row.
    assert all(leg.algo_pick is None for leg in row.legs)
    # And it is exactly the auto-entry selection.
    assert service.option_order_args(service._without_expiring_legs(row, EngineConfigModel()))[
        "option_symbol"] == "NIFTY24000CE"


def test_algo_pick_with_a_directional_vehicle_marks_nothing():
    cfg = EngineConfigModel(directional_mode=True, vehicle="deep_itm_options", target_delta=0.87)
    [out] = service.annotate_algo_picks([_spot_row()], cfg)
    assert all(leg.algo_pick is False for leg in out.legs)
    assert "deep-ITM" in out.algo_pick_note

    cfg = EngineConfigModel(directional_mode=True, vehicle="futures",
                            enabled_vehicles=["otm_options", "futures"])
    [out] = service.annotate_algo_picks([_spot_row()], cfg)
    assert all(leg.algo_pick is False for leg in out.legs)
    assert "future" in out.algo_pick_note


def test_algo_pick_on_derivatives_rows_and_view_only_rows():
    leg_now = OptionLeg(moneyness="ATM", option_type="CE", option_symbol="NEAR", strike=100,
                        expiry=datetime.now(_IST).date().isoformat(), lot_size=75)
    leg_later = OptionLeg(moneyness="ATM", option_type="CE", option_symbol="LATER", strike=100,
                          expiry=_future(20), lot_size=75)
    row = _spot_row(source="derivatives", legs=[leg_now, leg_later])
    [out] = service.annotate_algo_picks([row], EngineConfigModel())
    assert {l.option_symbol: l.algo_pick for l in out.legs} == {"NEAR": False, "LATER": True}
    view = _spot_row(view_only=True)
    [out] = service.annotate_algo_picks([view], EngineConfigModel())
    assert all(leg.algo_pick is None for leg in out.legs)
