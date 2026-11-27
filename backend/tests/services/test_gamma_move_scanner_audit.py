"""Scanner audit regressions: closed-bar discipline, tick-path IO, row semantics."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.engines.gamma_move import (
    Candle, ContractEngine, GammaMoveConfig, InstrumentRef, WatchContract,
)
from app.services import gamma_move_scanner as scanner

IST = timezone(timedelta(hours=5, minutes=30))
BASE = datetime(2026, 10, 5, 9, 15, tzinfo=IST)


def bar(i: int, *, close: float = 100.0, volume: float = 100.0, oi: float = 1000.0) -> Candle:
    return Candle(
        int((BASE + timedelta(minutes=5 * i)).timestamp() * 1000),
        close, 101.0, 99.0, close, volume, oi,
    )


def watch(symbol: str = "RELIANCE26OCT3000CE", token: str = "222", dte: int = 5) -> WatchContract:
    return WatchContract(
        underlying="RELIANCE", underlying_token=111, list_name="BREAKOUT-CE",
        instrument=InstrumentRef(token, symbol, "CE", 3000, "2026-10-29", 10, 0.05, "NFO"),
        tag="HOI-1", oi=10_000, candidates_n=1, ref_price=102.0, zone_edge=103.0,
        atr_pct=3.0, build_oi=10_000, chain_ltp=100.0, dte=dte,
    )


@pytest.fixture(autouse=True)
def _clean():
    scanner.clear_runtime()
    scanner.reset_bar_input_cache()
    yield
    scanner.clear_runtime()
    scanner.reset_bar_input_cache()


def test_a_bar_that_has_just_opened_is_still_forming():
    rows = [bar(0), bar(1)]
    # Exactly at the second bar's open timestamp: it has no closed data yet.
    assert scanner._completed(rows, 5, rows[-1].ts_ms) == [rows[0]]


def test_bar_close_inputs_are_persisted_once_per_tick_batch(monkeypatch):
    from app.services import db

    writes: list[str] = []
    monkeypatch.setattr(db, "get_config", lambda key, default="": default)
    monkeypatch.setattr(db, "set_config", lambda key, value: writes.append(key))
    monkeypatch.setattr(db, "get_config_strict", lambda key, default="": default)
    monkeypatch.setattr(db, "set_config_strict", lambda key, value: writes.append(key))

    cfg = GammaMoveConfig().validate()
    runtimes = {}
    ticks = []
    next_slot_ts = bar(20).ts_ms + 1_000
    for n in range(12):
        w = watch(symbol=f"SYM{n}CE", token=str(500 + n))
        rt = scanner.RuntimeWatch(
            contract=w, engine=ContractEngine(w, cfg),
            closed_bars=[bar(i) for i in range(19)], underlying_bars=[], spot=102.0,
            forming=bar(19), oi_peak_today=1000.0, oi_peak_day=BASE.date(),
        )
        runtimes[500 + n] = rt
        ticks.append({
            "instrument_token": 500 + n, "last_price": 100.0,
            "volume_traded": 5_000, "oi": 990, "exchange_timestamp": next_slot_ts,
        })
    scanner._runtime["u1"] = runtimes

    scanner.process_ticks("u1", ticks)

    assert len(writes) == 1  # one write for 12 contracts, not 12
    assert all(rt.last_tick_ms == next_slot_ts for rt in runtimes.values())


def test_watch_row_shows_a_premium_stop_only_where_the_reference_has_one():
    cfg = GammaMoveConfig().validate()
    for dte, expect_stop in ((1, True), (5, False)):
        w = watch(dte=dte)
        engine = ContractEngine(w, cfg)
        engine.last_eval = replace(
            __import__("app.engines.gamma_move", fromlist=["Evaluation"]).Evaluation(ts_ms=1),
            consol_lo=97.5,
        )
        rt = scanner.RuntimeWatch(
            contract=w, engine=engine, closed_bars=[bar(0)], underlying_bars=[], spot=102.0,
        )
        stop = scanner.watch_view(rt)["levels"]["stop"]
        assert (stop == 97.5) if expect_stop else (stop is None)


def test_watch_row_is_stamped_at_the_close_of_its_last_closed_bar():
    cfg = GammaMoveConfig().validate()
    w = watch()
    last = bar(3)
    rt = scanner.RuntimeWatch(
        contract=w, engine=ContractEngine(w, cfg),
        closed_bars=[bar(2), last], underlying_bars=[], spot=102.0,
    )
    assert scanner.watch_view(rt)["at_ms"] == last.ts_ms + 5 * 60_000

@pytest.mark.parametrize('stamp', [None, '2026-10-05T15:39:00+05:30', '2026-10-05T08:59:00+05:30'])
def test_missing_and_out_of_session_exchange_times_never_create_bars(stamp):
    w = watch()
    rt = scanner.RuntimeWatch(contract=w, engine=ContractEngine(w, GammaMoveConfig().validate()),
                              closed_bars=[], underlying_bars=[], spot=102)
    scanner._runtime['u1'] = {222: rt}
    tick = {'instrument_token': 222, 'last_price': 102, 'oi': 900}
    if stamp: tick['exchange_timestamp'] = stamp
    assert scanner.process_ticks('u1', [tick]) == []
    assert rt.forming is None and rt.last_tick_ms == 0
    diagnostic = scanner._stats['u1']['tick_diagnostics'][-1]
    assert diagnostic['received_at_ms'] > 0
    assert diagnostic['reason'] == ('timestamp_missing' if stamp is None else 'outside_continuous_session')


@pytest.mark.parametrize("oi", [None, True, float("nan"), float("inf"), -1])
def test_unobserved_oi_does_not_enter_or_replace_observation(monkeypatch, oi):
    w = watch()
    engine = ContractEngine(w, GammaMoveConfig().validate())
    rt = scanner.RuntimeWatch(w, engine, [bar(i) for i in range(20)], [], 102.0,
                              oi_peak_today=1000.0, oi_peak_day=BASE.date())
    scanner._runtime["u1"] = {222: rt}
    calls = []
    monkeypatch.setattr(engine, "breakout", lambda *args, **kwargs: calls.append(kwargs))
    tick = {"instrument_token": 222, "last_price": 102.0, "volume_traded": 5000,
            "exchange_timestamp": bar(20).ts_ms + 1000, "oi": oi}
    assert scanner.process_ticks("u1", [tick]) == []
    assert calls == []
    assert rt.oi_peak_today == 1000.0
    assert scanner.observed_oi(rt.forming.oi) is None


def test_zero_oi_is_passed_as_measurement(monkeypatch):
    w = watch()
    engine = ContractEngine(w, GammaMoveConfig().validate())
    rt = scanner.RuntimeWatch(w, engine, [bar(i) for i in range(20)], [], 102.0,
                              oi_peak_today=1000.0, oi_peak_day=BASE.date())
    scanner._runtime["u1"] = {222: rt}
    calls = []
    rt.last_underlying_tick_ms = bar(20).ts_ms
    monkeypatch.setattr(engine, "breakout", lambda *args, **kwargs: calls.append(kwargs))
    scanner.process_ticks("u1", [{"instrument_token":222, "last_price":102.0,
        "volume_traded":5000, "exchange_timestamp":bar(20).ts_ms+1000, "oi":0}])
    assert calls[0]["oi_now"] == 0
    assert calls[0]["oi_peak_value"] == 1000
    assert rt.forming.oi == 0


def test_later_underlying_tick_cannot_affect_earlier_option_in_batch(monkeypatch):
    w = watch()
    engine = ContractEngine(w, GammaMoveConfig().validate())
    rt = scanner.RuntimeWatch(w, engine, [bar(i) for i in range(20)], [], 102.0,
                              oi_peak_today=1000.0, oi_peak_day=BASE.date())
    scanner._runtime["u1"] = {222: rt}
    spots = []
    monkeypatch.setattr(engine, "breakout", lambda *args, **kwargs: spots.append(args[3]))
    ts = bar(20).ts_ms + 1000
    rt.last_underlying_tick_ms = ts-1000
    scanner.process_ticks("u1", [
        {"instrument_token":111, "last_price":150.0, "volume_traded":1000, "exchange_timestamp":ts+1000},
        {"instrument_token":222, "last_price":102.0, "volume_traded":5000, "exchange_timestamp":ts, "oi":900},
    ])
    assert spots == [102.0]
    assert rt.spot == 150.0
    scanner.process_ticks("u1", [{"instrument_token":222, "last_price":103.0,
        "volume_traded":5100, "exchange_timestamp":ts+500, "oi":890}])
    assert spots == [102.0]


@pytest.mark.parametrize("now,peak", [(None,1000),(-1,1000),(float("nan"),1000),
    (900,float("inf")),(True,1000),(1001,1000),(0,0)])
def test_invalid_oi_drop_is_not_a_signal_measurement(now, peak):
    from app.engines.gamma_move.trigger import oi_drop
    assert oi_drop(now, peak) is None


def test_measured_zero_oi_has_full_drop():
    from app.engines.gamma_move.trigger import oi_drop
    assert oi_drop(0, 1000) == 1.0


@pytest.mark.parametrize("raw", [True,False,float("nan"),float("inf"),-1,0,1e30,"bad",""])
def test_malformed_quote_timestamp_never_raises_or_falls_back_to_trade_time(raw):
    assert scanner._tick_ts_ms({"exchange_timestamp":raw,"last_trade_time":bar(1).ts_ms},0)==0


def test_exchange_local_timestamp_is_ist_and_last_trade_time_is_not_quote_time():
    assert scanner._tick_ts_ms({"timestamp":"2026-10-05 09:15:00"},0)==bar(0).ts_ms
    assert scanner._tick_ts_ms({"last_trade_time":bar(0).ts_ms},0)==0


@pytest.mark.parametrize("oi",[None,True,float("nan"),float("inf"),-1,0.5])
def test_relevant_missing_or_invalid_oi_blocks_rank_not_just_one_contract(oi):
    cfg=GammaMoveConfig().validate()
    rows=[{"strike":105,"oi":10000,"last_price":100},
          {"strike":105,"oi":oi,"last_price":100}]
    assert not scanner._ranking_evidence_complete(rows,"CE",100,105,cfg)


def test_zero_oi_is_measured_and_irrelevant_strike_does_not_block_rank():
    cfg=GammaMoveConfig().validate()
    rows=[{"strike":105,"oi":0,"last_price":None},
          {"strike":99,"oi":None,"last_price":None}]
    assert scanner._ranking_evidence_complete(rows,"CE",100,105,cfg)


@pytest.mark.parametrize("field,value",[("instrument_token",True),("instrument_token","bad"),
    ("last_price",True),("last_price",float("inf")),("volume_traded",None),
    ("volume_traded",True),("volume_traded",float("nan")),("volume_traded",-1),
    ("volume_traded",0.5)])
def test_bad_tick_cannot_abort_batch_or_mutate_runtime(field,value):
    w=watch()
    rt=scanner.RuntimeWatch(w,ContractEngine(w,GammaMoveConfig().validate()),[],[],102.0)
    scanner._runtime["u1"]={222:rt}
    tick={"instrument_token":222,"last_price":102.0,"volume_traded":5000,
          "oi":900,"exchange_timestamp":bar(20).ts_ms+1000}
    assert scanner.process_ticks("u1",[{**tick,field:value}])==[]
    assert rt.forming is None and rt.last_tick_ms==0
    assert scanner._stats["u1"]["tick_diagnostics"][-1]["reason"]=="invalid_token_price_or_volume"


def test_volume_regression_and_gap_are_sticky_until_rebuild():
    w=watch()
    rt=scanner.RuntimeWatch(w,ContractEngine(w,GammaMoveConfig().validate()),[bar(0)],[],102,
                            oi_peak_day=BASE.date())
    scanner._stream_check(rt,underlying=False,ts_ms=bar(1).ts_ms,cumulative=200)
    assert not rt.stream_blockers
    rt.forming=bar(1)
    scanner._stream_check(rt,underlying=False,ts_ms=bar(1).ts_ms+1,cumulative=190)
    assert "OPTION_CUMULATIVE_VOLUME_REGRESSION" in rt.stream_blockers
    scanner._stream_check(rt,underlying=False,ts_ms=bar(3).ts_ms,cumulative=500)
    assert "OPTION_BAR_GAP" in rt.stream_blockers
    scanner._stream_check(rt,underlying=False,ts_ms=bar(3).ts_ms+1,cumulative=600)
    assert "OPTION_CUMULATIVE_VOLUME_REGRESSION" in rt.stream_blockers


@pytest.mark.parametrize("option_first",[True,False])
def test_equal_timestamp_cross_instrument_batch_cannot_authorize_e1(monkeypatch,option_first):
    w=watch()
    engine=ContractEngine(w,GammaMoveConfig(entry_trigger="live_breakout").validate())
    rt=scanner.RuntimeWatch(w,engine,[bar(i) for i in range(20)],[],102,
                            oi_peak_day=BASE.date(),oi_peak_today=1000)
    ts=bar(20).ts_ms+1000
    rt.last_underlying_tick_ms=ts-1000
    scanner._runtime["u1"]={222:rt}
    calls=[]
    monkeypatch.setattr(engine,"breakout",lambda *a,**kw:calls.append(kw))
    option=dict(instrument_token=222,last_price=102,volume_traded=5000,oi=900,exchange_timestamp=ts)
    spot=dict(instrument_token=111,last_price=102,volume_traded=1000,exchange_timestamp=ts)
    scanner.process_ticks("u1",[option,spot] if option_first else [spot,option])
    assert not calls
