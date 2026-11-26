"""Observed prices must not borrow extrema after a configured replay deadline."""
import pandas as pd
import pytest
from app.engines.backtest import unified_engine as engine
from app.schemas.backtest import UnifiedBacktestRequest


def tape(start='2026-05-04 13:00', periods=25, freq='5min'):
    return [dict(timestamp=t.isoformat(), open=100.0, high=101.0, low=99.0,
                 close=100.0, volume=1000.0) for t in pd.date_range(start, periods=periods, freq=freq)]


def request(**overrides):
    return UnifiedBacktestRequest(**{
        'strategy':'supertrend', 'symbol':'NIFTY 50', 'lot_size':1,
        'timeframe':'5m', 'dynamic_mode':False, 'stop_points':20.0,
        'target_points':20.0, 'slippage_points':0.0, 'brokerage_per_order':0.0,
        'session_cutoff_hour':14, 'session_cutoff_min':45, **overrides})


@pytest.fixture
def one_entry(monkeypatch):
    def signals(frame, *_):
        return pd.Series(frame.index == 0), pd.Series(False, index=frame.index)
    monkeypatch.setattr(engine, 'generate_strategy_signals', signals)


def test_cutoff_never_uses_the_following_candles_extrema(one_entry):
    bars=tape()
    bars[21].update(open=90.0, high=140.0, low=85.0, close=130.0)
    trade=engine.run_unified_backtest(bars, request()).trades[0]
    assert trade.exit_reason=='SESSION_CUTOFF'
    assert trade.exit_price==100.0
    assert pd.Timestamp(trade.exit_time)==pd.Timestamp('2026-05-04 14:45')


@pytest.mark.parametrize('side', ['LONG','SHORT'])
def test_cutoff_inside_a_coarse_bar_uses_the_earlier_observed_open(one_entry,monkeypatch,side):
    if side=='SHORT':
        monkeypatch.setattr(engine,'generate_strategy_signals',lambda f,*_: (pd.Series(False,index=f.index),pd.Series(f.index==0)))
    bars=tape()
    bars[20].update(open=105.0, high=140.0, low=60.0, close=130.0)
    trade=engine.run_unified_backtest(bars,request(session_cutoff_min=42)).trades[0]
    assert trade.exit_reason=='SESSION_CUTOFF'
    assert trade.exit_price==105.0
    assert trade.exit_time==bars[20]['timestamp']
    assert trade.exit_time_kind=='BAR_OPEN'


def test_missing_cutoff_quote_does_not_invent_a_late_close(one_entry):
    bars=[b for i,b in enumerate(tape()) if i not in (20,21)]
    with pytest.raises(ValueError,match='cutoff observation'):
        engine.run_unified_backtest(bars,request())


def test_missing_cutoff_is_irrelevant_when_an_earlier_stop_already_closed(one_entry):
    bars=tape();bars[3].update(low=75.0,close=80.0)
    bars=[b for i,b in enumerate(bars) if i not in (20,21)]
    result=engine.run_unified_backtest(bars,request())
    assert len(result.trades)==1 and result.trades[0].exit_reason=='STOP_LOSS'


def test_next_session_cannot_supply_an_unobserved_prior_day_cutoff(one_entry):
    bars=tape(periods=20)+tape('2026-05-05 09:15',periods=5)
    with pytest.raises(ValueError,match='cutoff observation'):
        engine.run_unified_backtest(bars,request())


def test_terminal_mark_and_equity_are_dated_when_close_is_available(one_entry):
    bars=tape(periods=20)
    result=engine.run_unified_backtest(bars,request())
    end=pd.Timestamp(bars[-1]['timestamp'])+pd.Timedelta(minutes=5)
    assert pd.Timestamp(result.open_positions[0].mark_time)==end
    assert pd.Timestamp(result.equity_curve[-1].timestamp)==end
    assert pd.Timestamp(result.end_date)==end


def test_intrabar_stop_has_an_explicit_observation_window(one_entry):
    bars=tape();bars[3].update(low=75.0,close=80.0)
    trade=engine.run_unified_backtest(bars,request()).trades[0]
    assert trade.exit_time_kind=='INTRABAR_ASSUMED'
    assert trade.exit_time_lower_bound==bars[3]['timestamp']
    assert pd.Timestamp(trade.exit_time)==pd.Timestamp(bars[3]['timestamp'])+pd.Timedelta(minutes=5)
    assert trade.exit_time_upper_bound==trade.exit_time


def test_opening_gap_still_precedes_a_coarse_cutoff(one_entry):
    bars=tape();bars[20].update(open=70.0,high=140.0,low=60.0,close=130.0)
    trade=engine.run_unified_backtest(bars,request(session_cutoff_min=42)).trades[0]
    assert trade.exit_reason=='STOP_LOSS' and trade.exit_price==70.0
    assert trade.exit_time_kind=='BAR_OPEN'
    assert trade.mae_points==30.0 and trade.mfe_points==1.0


def test_direct_input_cannot_claim_the_requested_provider_without_evidence(one_entry):
    result=engine.run_unified_backtest(tape(),request(data_source='kite'))
    assert result.data_source=='UNVERIFIED_INPUT'


@pytest.mark.parametrize('timeframe',['day','mtf_confluence','garbage'])
def test_generic_replay_refuses_unimplemented_timeframes(timeframe):
    with pytest.raises(ValueError,match='timeframe'):
        request(timeframe=timeframe)


@pytest.mark.parametrize('closing',['not-a-date','2026-05-04T12:59:00','2026-05-04T13:06:00',None])
def test_invalid_explicit_closing_observation_is_refused(one_entry,closing):
    bars=tape()
    for b in bars:b['bar_close_timestamp']=(pd.Timestamp(b['timestamp'])+pd.Timedelta(minutes=5)).isoformat()
    bars[0]['bar_close_timestamp']=closing
    with pytest.raises(ValueError,match='closing observation'):
        engine.run_unified_backtest(bars,request())


def test_shortened_provider_bar_marks_at_its_actual_closing_observation(one_entry):
    bars=tape(periods=20)
    for b in bars:b['bar_close_timestamp']=(pd.Timestamp(b['timestamp'])+pd.Timedelta(minutes=5)).isoformat()
    bars[-1]['bar_close_timestamp']=(pd.Timestamp(bars[-1]['timestamp'])+pd.Timedelta(minutes=2)).isoformat()
    result=engine.run_unified_backtest(bars,request())
    assert result.open_positions[0].mark_time==bars[-1]['bar_close_timestamp']
    assert result.equity_curve[-1].timestamp==bars[-1]['bar_close_timestamp']


@pytest.mark.parametrize('explicit_close', [False, True])
def test_overlapping_observation_windows_refuse_before_replay(one_entry, explicit_close):
    bars = tape(periods=25, freq='1min')
    if explicit_close:
        for bar in bars:
            bar['bar_close_timestamp'] = (pd.Timestamp(bar['timestamp']) + pd.Timedelta(minutes=2)).isoformat()
    with pytest.raises(engine.ReplayObservationUnavailable, match='Overlapping historical bar observations'):
        engine.run_unified_backtest(bars, request())


@pytest.mark.parametrize('spacing, duration', [('5min', 5), ('5min', 2), ('10min', 5)])
def test_nonoverlapping_observation_windows_remain_supported(monkeypatch, spacing, duration):
    bars = tape(periods=25, freq=spacing)
    for bar in bars:
        bar['bar_close_timestamp'] = (pd.Timestamp(bar['timestamp']) + pd.Timedelta(minutes=duration)).isoformat()
    monkeypatch.setattr(engine, 'generate_strategy_signals', lambda frame, *_: (
        pd.Series(False, index=frame.index), pd.Series(False, index=frame.index)))
    result = engine.run_unified_backtest(bars, request())
    assert result.metrics.total_trades == 0
    assert [pd.Timestamp(point.timestamp) for point in result.equity_curve] == sorted(
        pd.Timestamp(bar['bar_close_timestamp']) for bar in bars)
