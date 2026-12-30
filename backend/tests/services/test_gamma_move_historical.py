from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.engines.gamma_move import GammaMoveConfig, InstrumentRef, WatchContract
from app.services import gamma_move_historical as replay

IST = timezone(timedelta(hours=5, minutes=30))
DAY = date(2026, 10, 5)


def _row(ts: datetime, *, close: float = 100.0, volume: float = 100.0,
         oi: float = 1000.0, high: float = 101.0, low: float = 99.0):
    return [
        ts.isoformat(), close, high, low, close, volume, oi,
    ]


def _watch() -> WatchContract:
    return WatchContract(
        underlying="RELIANCE",
        underlying_token=111,
        list_name="BREAKOUT-CE",
        instrument=InstrumentRef(
            instrument_id="222",
            tradingsymbol="RELIANCE26OCT3000CE",
            option_type="CE",
            strike=3000,
            expiry="2026-10-29",
            lot_size=10,
            tick_size=0.05,
            exchange="NFO",
        ),
        tag="HOI-1",
        oi=10_000,
        candidates_n=1,
        ref_price=102.0,
        zone_edge=103.0,
        atr_pct=3.0,
        build_oi=10_000,
        chain_ltp=100.0,
        dte=5,
    )


def _option_five():
    prev = datetime(2026, 10, 1, 13, 30, tzinfo=IST)
    rows = [
        _row(prev + timedelta(minutes=5 * i), volume=100, oi=1000)
        for i in range(19)
    ]
    rows += [
        _row(datetime(2026, 10, 5, 9, 15, tzinfo=IST),
             close=100.0, volume=200, oi=1000),
        _row(datetime(2026, 10, 5, 9, 20, tzinfo=IST),
             close=100.5, volume=200, oi=900),
    ]
    return rows


def _option_one():
    rows = []
    for minute in range(15, 25):
        rows.append(_row(
            datetime(2026, 10, 5, 9, minute, tzinfo=IST),
            close=100.5,
            volume=40,
            oi=1000 if minute < 20 else 900,
        ))
    # First minute of the *next* 5m slot. This is the first causal E1 chance.
    rows.append(_row(
        datetime(2026, 10, 5, 9, 25, tzinfo=IST),
        close=102.0,
        high=102.0,
        low=100.5,
        volume=200,
        oi=900,
    ))
    return rows


def _underlying_five():
    return [
        _row(datetime(2026, 10, 5, 9, 15, tzinfo=IST),
             close=101.0, high=101.2, low=100.8, volume=10_000, oi=0),
        _row(datetime(2026, 10, 5, 9, 20, tzinfo=IST),
             close=102.0, high=102.2, low=101.8, volume=10_000, oi=0),
    ]


def _underlying_one():
    return [
        _row(datetime(2026, 10, 5, 9, minute, tzinfo=IST),
             close=102.0, high=102.1, low=101.9, volume=2_000, oi=0)
        for minute in range(15, 26)
    ]


@pytest.mark.asyncio
async def test_partial_historical_replay_never_marks_truncated_universe_complete(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from app.engines.gamma_move import GammaMoveConfig
    from app.services import gamma_move_historical as replay

    day = date(2026, 10, 1)
    cfg = GammaMoveConfig().validate()
    client = SimpleNamespace()

    async def underlyings(*_args, **_kwargs):
        ctx = SimpleNamespace()
        return [], {'GOOD': ctx}, ['BAD: broker timeout'], []

    async def watches(*_args, **_kwargs):
        return [], []

    monkeypatch.setattr(replay, '_underlyings', underlyings)
    monkeypatch.setattr(replay, '_watches_at', watches)
    monkeypatch.setattr(
        'app.services.exchanges.kite.accounts.get_active',
        lambda _uid: SimpleNamespace(),
    )
    async def acquire(_acct):
        return client
    monkeypatch.setattr('app.services.exchanges.kite.accounts.acquire_client', acquire)

    result = await replay.replay_day('u1', day, cfg)

    assert result['complete'] is False
    assert 'broker timeout' in result['issue']


@pytest.mark.asyncio
async def test_fully_observed_zero_watch_day_is_a_completed_zero(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    from app.engines.gamma_move import GammaMoveConfig
    from app.services import gamma_move_historical as replay

    day = date(2026, 10, 1)
    cfg = GammaMoveConfig().validate()
    client = SimpleNamespace()

    async def underlyings(*_args, **_kwargs):
        ctx = SimpleNamespace()
        return [], {'GOOD': ctx}, [], []

    async def watches(*_args, **_kwargs):
        return [], []

    monkeypatch.setattr(replay, '_underlyings', underlyings)
    monkeypatch.setattr(replay, '_watches_at', watches)
    monkeypatch.setattr(
        'app.services.exchanges.kite.accounts.get_active',
        lambda _uid: SimpleNamespace(),
    )
    async def acquire(_acct):
        return client
    monkeypatch.setattr('app.services.exchanges.kite.accounts.acquire_client', acquire)

    result = await replay.replay_day('u1', day, cfg)

    assert result['complete'] is True
    assert result['issue'] == ''
    assert result['watchlist'] == []
    assert result['signals'] == []


@pytest.mark.asyncio
async def test_replay_uses_minute_high_when_intraminute_e1_reverts_before_close(monkeypatch):
    cfg = GammaMoveConfig(entry_trigger="live_breakout").validate()

    one = _option_one()
    # Reference E1 is tick-driven: this minute traded through the base at 102,
    # but closed back below it. Historical close-only replay used to miss it.
    one[-1] = _row(
        datetime(2026, 10, 5, 9, 25, tzinfo=IST),
        close=100.5,
        high=102.0,
        low=100.0,
        volume=200,
        oi=900,
    )

    async def historical(_client, _pacer, token, interval, _frm, _to, _oi):
        if token == 222 and interval == "5minute":
            return _option_five()
        if token == 222 and interval == "minute":
            return one
        if token == 111 and interval == "5minute":
            return _underlying_five()
        if token == 111 and interval == "minute":
            return _underlying_one()
        return []

    monkeypatch.setattr(replay, "_historical", historical)
    start = replay._clock_ms(DAY, "09:20")
    end = replay._clock_ms(DAY, "09:26")

    signals, _engine = await replay._replay_watch(
        object(), cfg, _watch(), DAY, start, end
    )

    assert len(signals) == 1
    assert signals[0].tier == "ENTRY"
    assert signals[0].ltp == 102.0
    assert signals[0].at_ms == end


@pytest.mark.asyncio
async def test_replay_does_not_fire_e1_from_same_bar_that_arms_e2(monkeypatch):
    cfg = GammaMoveConfig(entry_trigger="live_breakout").validate()

    async def historical(_client, _pacer, token, interval, _frm, _to, _oi):
        if token == 222 and interval == "5minute":
            return _option_five()
        if token == 222 and interval == "minute":
            return _option_one()
        if token == 111 and interval == "5minute":
            return _underlying_five()
        if token == 111 and interval == "minute":
            return _underlying_one()
        return []

    monkeypatch.setattr(replay, "_historical", historical)
    start = replay._clock_ms(DAY, "09:20")

    same_bar_end = replay._clock_ms(DAY, "09:25")
    signals, engine = await replay._replay_watch(
        object(), cfg, _watch(), DAY, start, same_bar_end
    )
    assert signals == []
    assert engine is not None
    assert engine.state.value == "ARMED"

    next_minute_end = replay._clock_ms(DAY, "09:26")
    signals, _engine = await replay._replay_watch(
        object(), cfg, _watch(), DAY, start, next_minute_end
    )
    assert len(signals) == 1
    assert signals[0].tier == "ENTRY"
    assert signals[0].at_ms == next_minute_end

@pytest.mark.asyncio
async def test_replay_day_is_incomplete_when_selected_contract_has_no_usable_history(monkeypatch):
    from app.services.exchanges.kite import accounts

    cfg = GammaMoveConfig().validate()
    watch = _watch()

    monkeypatch.setattr(accounts, "get_active", lambda _uid: object())

    async def acquire_client(_acct):
        return object()

    async def underlyings(_uid, _cfg, _client, _day):
        return [], {"RELIANCE": object()}, [], []

    async def watches_at(_uid, _cfg, _client, _day, _dump, _contexts, _build_ms):
        return [watch], []

    async def no_usable_history(_client, _cfg, _watch, _day, _start_ms, _end_ms):
        return [], None

    monkeypatch.setattr(accounts, "acquire_client", acquire_client)
    monkeypatch.setattr(replay, "_underlyings", underlyings)
    monkeypatch.setattr(replay, "_watches_at", watches_at)
    monkeypatch.setattr(replay, "_replay_watch", no_usable_history)

    result = await replay.replay_day("default", DAY, cfg)

    assert result["complete"] is False
    assert result["signals"] == []
    assert result["watchlist"] == []
    assert "RELIANCE26OCT3000CE: replay unavailable" in result["issue"]
    assert "insufficient historical warmup" in result["issue"]
    assert any("insufficient historical warmup" in row for row in result["coverage"])

@pytest.mark.asyncio
async def test_replay_resets_reference_engine_between_warmup_sessions(monkeypatch):
    cfg = GammaMoveConfig().validate()

    async def historical(_client, _pacer, token, interval, _frm, _to, _oi):
        if token == 222 and interval == "5minute":
            return _option_five()
        if token == 222 and interval == "minute":
            return _option_one()
        if token == 111 and interval == "5minute":
            return _underlying_five()
        if token == 111 and interval == "minute":
            return _underlying_one()
        return []

    class SpyEngine:
        def __init__(self, _watch, _cfg):
            self.reset_calls = 0

        def reset_day(self):
            self.reset_calls += 1

        def on_bar_close(self, *_args, **_kwargs):
            return None

    monkeypatch.setattr(replay, "_historical", historical)
    monkeypatch.setattr(replay, "ContractEngine", SpyEngine)

    start = replay._clock_ms(DAY, "09:20")
    signals, engine = await replay._replay_watch(
        object(), cfg, _watch(), DAY, start, start
    )

    assert signals == []
    assert engine is not None
    assert engine.reset_calls >= 1


@pytest.mark.asyncio
async def test_selected_watch_is_followed_to_close_even_if_later_build_drops_it(monkeypatch):
    from types import SimpleNamespace
    cfg=GammaMoveConfig();calls=[]
    async def acquire(_):return object()
    async def underlyings(*_):return [],{'RELIANCE':object()},[],[]
    async def watches(*args):
        clock=datetime.fromtimestamp(args[-1]/1000,IST).strftime('%H:%M')
        return ([_watch()] if clock=='09:20' else []),[]
    async def run(client,cfg,watch,day,start,end):calls.append((start,end));return [],object()
    monkeypatch.setattr('app.services.exchanges.kite.accounts.get_active',lambda _:SimpleNamespace())
    monkeypatch.setattr('app.services.exchanges.kite.accounts.acquire_client',acquire)
    monkeypatch.setattr(replay,'_underlyings',underlyings)
    monkeypatch.setattr(replay,'_watches_at',watches)
    monkeypatch.setattr(replay,'_replay_watch',run)
    monkeypatch.setattr(replay,'_watch_row',lambda *args:{'id':'watch:test'})
    await replay.replay_day('retain-test',DAY,cfg)
    assert len(calls)==1
    assert calls[0][1]==replay._clock_ms(DAY,replay._SESSION_END)


@pytest.mark.parametrize("oi", [None, float("nan"), float("inf"), -1, "", True])
def test_historical_option_oi_is_not_coerced_to_zero(oi):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_OI_"):
        replay._historical_option_bars([_row(ts, oi=oi)], 1, replay._clock_ms(DAY, "09:16"))


def test_missing_oi_column_is_not_measured_zero():
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_OI_UNAVAILABLE"):
        replay._historical_option_bars([_row(ts)[:6]], 1, replay._clock_ms(DAY, "09:16"))
    bars = replay._historical_option_bars([_row(ts, oi=0)], 1, replay._clock_ms(DAY, "09:16"))
    assert len(bars) == 1 and bars[0].oi == 0


def test_historical_oi_validation_obeys_completed_bar_boundary():
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    future = _row(ts + timedelta(minutes=1), oi=None)
    bars = replay._historical_option_bars([future, _row(ts)], 1, replay._clock_ms(DAY, "09:16"))
    assert len(bars) == 1 and bars[0].oi == 1000


@pytest.mark.asyncio
async def test_missing_oi_at_breakout_blocks_reconstructed_signal(monkeypatch):
    cfg = GammaMoveConfig(entry_trigger="live_breakout").validate()
    one = _option_one()
    one[-1] = one[-1][:6]

    async def historical(_client, _pacer, token, interval, _frm, _to, _oi):
        if token == 222:
            return _option_five() if interval == "5minute" else one
        return _underlying_five() if interval == "5minute" else _underlying_one()

    monkeypatch.setattr(replay, "_historical", historical)
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_OI_UNAVAILABLE"):
        await replay._replay_watch(object(), cfg, _watch(), DAY,
                                   replay._clock_ms(DAY, "09:20"),
                                   replay._clock_ms(DAY, "09:26"))


@pytest.mark.asyncio
async def test_watchlist_quote_reports_missing_oi_as_fetch_failure(monkeypatch):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)

    async def historical(*args):
        return [_row(ts)[:6]]

    monkeypatch.setattr(replay, "_historical", historical)
    errors = []
    result = await replay._historical_contract_quote(
        object(), object(), {"instrument_token": 222}, DAY,
        replay._clock_ms(DAY, "09:20"), errors,
    )
    assert result is None
    assert len(errors) == 1
    assert "HISTORICAL_OPTION_OI_UNAVAILABLE" in str(errors[0])


@pytest.mark.asyncio
@pytest.mark.parametrize("missing_token,missing_interval", [(222, "minute"), (111, "minute"), (222, "5minute"), (111, "5minute")])
async def test_missing_clock_slot_never_reorders_e1_e2(monkeypatch, missing_token, missing_interval):
    cfg = GammaMoveConfig(entry_trigger="live_breakout").validate()
    async def historical(_client, _pacer, token, interval, _frm, _to, _oi):
        rows = (_option_five() if interval == "5minute" else _option_one()) if token == 222 else (_underlying_five() if interval == "5minute" else _underlying_one())
        if (token, interval) == (missing_token, missing_interval):
            rows = rows[:-1] if interval == "5minute" else rows[:5] + rows[6:]
        return rows
    monkeypatch.setattr(replay, "_historical", historical)
    with pytest.raises(ValueError, match="CLOCK_COVERAGE_UNAVAILABLE"):
        await replay._replay_watch(object(), cfg, _watch(), DAY,
                                   replay._clock_ms(DAY, "09:20"),
                                   replay._clock_ms(DAY, "09:26"))


@pytest.mark.asyncio
@pytest.mark.parametrize("rows_kind", ["empty", "stale", "zero"])
async def test_build_observation_absence_is_not_zero_oi(monkeypatch, rows_kind):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    async def historical(*args):
        if rows_kind == "empty":
            return []
        if rows_kind == "stale":
            return [_row(ts)]
        return [_row(ts + timedelta(minutes=5), oi=0)]
    monkeypatch.setattr(replay, "_historical", historical)
    errors = []
    result = await replay._historical_contract_quote(object(), object(), {"instrument_token": 222},
                                                      DAY, replay._clock_ms(DAY, "09:25"), errors)
    assert result is None
    if rows_kind == "zero":
        assert not errors
    else:
        assert len(errors) == 1
        assert "BUILD_OBSERVATION_UNAVAILABLE" in str(errors[0])


def test_historical_option_rejects_malformed_ohlcv():
    row = _row(datetime(2026, 10, 5, 9, 15, tzinfo=IST), high=90.0)
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_OHLCV_INVALID"):
        replay._historical_option_bars([row], 1, replay._clock_ms(DAY, "09:16"))

@pytest.mark.parametrize("field", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("bad", [None, True, False])
def test_closed_historical_option_rejects_missing_or_boolean_ohlcv(field, bad):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    row = _row(ts)
    row[field] = bad
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_CANDLE_INVALID"):
        replay._historical_option_bars([row], 1, replay._clock_ms(DAY, "09:16"))


def test_closed_dict_option_volume_must_be_observed():
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    row = dict(date=ts.isoformat(), open=100, high=101, low=99, close=100, oi=0)
    end = replay._clock_ms(DAY, "09:16")
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_CANDLE_INVALID"):
        replay._historical_option_bars([row], 1, end)
    bars = replay._historical_option_bars([dict(row, volume=0)], 1, end)
    assert len(bars) == 1 and bars[0].volume == 0 and bars[0].oi == 0

@pytest.mark.parametrize("bad", ["", [], {}, (), " ", "bad", float("inf"), float("nan")])
@pytest.mark.parametrize("as_dict", [False, True])
def test_closed_option_volume_rejects_nonnumeric_payloads(bad, as_dict):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    row = _row(ts)
    row[5] = bad
    if as_dict:
        row = dict(zip(("date", "open", "high", "low", "close", "volume", "oi"), row))
    with pytest.raises(ValueError, match="HISTORICAL_OPTION_CANDLE_INVALID"):
        replay._historical_option_bars([row], 1, replay._clock_ms(DAY, "09:16"))


@pytest.mark.parametrize("volume", [0, 0.0, "0", "12.5", 12.5])
def test_closed_option_volume_preserves_numeric_measurements(volume):
    ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)
    bars = replay._historical_option_bars([_row(ts, volume=volume)], 1,
                                         replay._clock_ms(DAY, "09:16"))
    assert len(bars) == 1 and bars[0].volume == float(volume)

@pytest.mark.asyncio
async def test_missing_build_aggregate_recovers_only_from_complete_minute_tape(monkeypatch):
    start=datetime(2026,10,5,9,20,tzinfo=IST)
    async def historical(client,pacer,token,interval,frm,to,oi):
        assert token==222 and oi
        return [] if interval=='5minute' else [_row(start+timedelta(minutes=i),oi=1000-i) for i in range(5)]
    monkeypatch.setattr(replay,'_historical',historical)
    errors=[]
    result=await replay._historical_contract_quote(object(),object(),{'instrument_token':222,'instrument_type':'CE'},DAY,replay._clock_ms(DAY,'09:25'),errors)
    assert result['oi']==996 and result['ltp']==100 and errors==[]

@pytest.mark.asyncio
@pytest.mark.parametrize('problem',['gap','missing_oi','future_only'])
async def test_build_minute_recovery_cannot_fill_or_look_ahead(monkeypatch,problem):
    start=datetime(2026,10,5,9,20,tzinfo=IST)
    rows=[_row(start+timedelta(minutes=i)) for i in range(5)]
    if problem=='gap':rows.pop(2)
    if problem=='missing_oi':rows[2][6]=None
    if problem=='future_only':rows=[_row(start+timedelta(minutes=i+5)) for i in range(5)]
    async def historical(client,pacer,token,interval,frm,to,oi):return [] if interval=='5minute' else rows
    monkeypatch.setattr(replay,'_historical',historical);errors=[]
    assert await replay._historical_contract_quote(object(),object(),{'instrument_token':222},DAY,replay._clock_ms(DAY,'09:25'),errors) is None
    assert 'BUILD_OBSERVATION_UNAVAILABLE' in str(errors[0])

@pytest.mark.asyncio
async def test_expired_session_stops_underlying_recovery_before_next_symbol(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from app.services.exchanges.kite.errors import KiteTokenError
    master=[{'name':'FIRST'},{'name':'SECOND'}]
    monkeypatch.setattr(replay,'_instrument_master_for_day',AsyncMock(return_value=(master,[{'exchange':'NSE','tradingsymbol':'FIRST','instrument_token':1},{'exchange':'NSE','tradingsymbol':'SECOND','instrument_token':2}],[])))
    monkeypatch.setattr(replay,'stock_underlyings',lambda *args:['FIRST','SECOND'])
    read=AsyncMock(side_effect=KiteTokenError('expired session'));monkeypatch.setattr(replay,'_historical',read)
    with pytest.raises(KiteTokenError):await replay._underlyings('owner',GammaMoveConfig(),SimpleNamespace(),DAY)
    assert read.await_count==1
