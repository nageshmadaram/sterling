from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from app.engines.stepup.php_directional import create_php_engine
from app.engines.stepup.hybrid_exit import HybridExitBook, exit_plan

DAY = '2026-12-16'


def state(symbol='ABB', opening=7434, side='BUY'):
    e = create_php_engine()
    s = e.seed_from_open_bar(symbol=symbol, session_date=DAY, session_open=opening,
                             bar0_close=opening+(1 if side=='BUY' else -1), ts='09:15:01')
    return e, s


def test_entry_is_unchanged_and_target_observation_does_not_reverse_or_reenter():
    e, s = state(); original = deepcopy(s)
    b = HybridExitBook(DAY)
    b.observe(s, [], 7435, '09:15:01', seed=True)
    assert s == original
    p = b.current['ABB']
    assert (p.entry, p.target, p.stop) == (7434, 7504, 7417)
    assert s.target_price == D('7516')
    # Target can close before PHP advances. It does not alter PHP direction,
    # rung, entry, timestamp or create a new hybrid entry on the next tick.
    s, ev, _ = e.on_tick(symbol='ABB',session_date=DAY,session_open=7434,ltp=7504,ts='09:15:20')
    before = deepcopy(s)
    b.observe(s, ev, 7504, '09:15:20')
    b.observe(s, [], 7503, '09:15:21')
    assert s == before and p.status == 'CLOSED' and p.reason == 'RUNG_TARGET_OBSERVED'
    assert p.exit_price == 7504 and b.counts['php_signals'] == 1 and b.counts['opened'] == 1


def test_sell_stop_and_unresolved_gap_do_not_invent_fills():
    _, s = state(side='SELL'); b = HybridExitBook(DAY)
    b.observe(s, [], 7433, '09:15:01', seed=True)
    b.observe(s, [], 7451.5, '09:15:10')
    p = b.current['ABB']
    assert p.status == 'CLOSED' and p.reason == 'STATIC_STOP_OBSERVED' and p.exit_price == 7451.5
    b = HybridExitBook(DAY); b.observe(s, [], 7433, '09:15:01', seed=True)
    b.observe(s, [], 7455, '09:17:00')
    assert b.current['ABB'].status == 'UNRESOLVED' and b.current['ABB'].exit_price is None


def test_candle_proxy_never_fills_target_or_admits_entry():
    _, s = state(); b = HybridExitBook(DAY)
    b.observe(s, [], 7435, '09:15:01', seed=True)
    b.observe(s, [], 7520, '09:16:00', evidence='candle_proxy')
    assert b.current['ABB'].status == 'OPEN' and b.current['ABB'].last_time == '09:15:01'
    b.observe(s, [], 7520, '09:16:01')
    assert b.current['ABB'].exit_price == 7520  # observed price, not theoretical target
    b = HybridExitBook(DAY); b.observe(s, [], 7435, '09:16:00', evidence='candle_proxy', seed=True)
    assert not b.current and b.counts['skipped'] == 1


def test_unsupported_and_wrong_side_rungs_are_unavailable():
    _, s = state()
    assert not exit_plan(replace(s,entry_index=5,entry_price=D('7800')))['available']
    assert not exit_plan(replace(s,entry_price=D('7510')))['available']
    b=HybridExitBook(DAY);b.observe(s, [], 7510, '09:15:01', seed=True)
    assert not b.current and b.recent[-1]['reason'] == 'ENTRY_OBSERVATION_OUTSIDE_EXIT_RANGE'


def test_php_replacement_without_observed_exit_is_unresolved_not_synthetic_close():
    e,s=state();b=HybridExitBook(DAY);b.observe(s, [], 7435, '09:15:01', seed=True)
    # A missed intermediate PHP transition is not evidence of a hybrid fill.
    event=type('Event',(),dict(direction='SELL',entry_index=0,entry_price=D('7434'),initial_stop=D('7451'),target_price=D('7352'),ts='09:15:20'))()
    b.observe(s,[event],7433,'09:15:20')
    assert b.recent[-1]['status']=='UNRESOLVED'
    assert b.recent[-1]['exit_price'] is None
    assert b.current['ABB'].direction=='SELL' and b.counts['php_signals']==2


def test_per_symbol_recovery_is_idempotent_and_feed_blocks_open_rows():
    _,s=state();a=HybridExitBook(DAY);b=HybridExitBook(DAY)
    a.observe(s, [], 7435, '09:15:01', seed=True)
    b.import_symbol('ABB',a);b.import_symbol('ABB',a)
    assert b.counts['opened']==1 and b.counts['php_signals']==1
    snap=b.snapshot(feed_blocked=True)
    assert snap['rows'][0]['status']=='UNRESOLVED' and not snap['live_execution']
    assert not snap['publisher_parity_verified']


def test_postclose_prices_never_settle_regular_session_observations():
    _,s=state();b=HybridExitBook(DAY);b.observe(s, [], 7435, '09:15:01', seed=True)
    b.observe(s, [], 7600, '16:00:00')
    assert b.current['ABB'].status=='OPEN'
    assert b.snapshot(session_ended=True)['rows'][0]['status']=='UNRESOLVED'


def test_live_runner_observer_cannot_change_php_entries_or_other_account():
    from app.services.stepup_signals import SessionRunner, _observe_hybrid
    a=SessionRunner('u1','a1',1,DAY);b=SessionRunner('u2','a2',1,DAY)
    for r in (a,b):
        r.engine.seed_from_open_bar(symbol='ABB',session_date=DAY,session_open=7434,bar0_close=7435,ts='09:15:01')
    before=deepcopy(a.engine.get_state('ABB'))
    _observe_hybrid(a,'ABB',7435,'09:15:01',seed=True)
    assert a.engine.get_state('ABB')==before and b.hybrid_exit_book.counts['opened']==0
    assert a.hybrid_exit_book.counts['opened']==1


def test_stale_snapshot_and_invalid_clock_are_explicit():
    import pytest
    _,s=state();b=HybridExitBook(DAY);b.observe(s, [], 7435, '09:15:01', seed=True)
    assert b.snapshot(as_of='09:17:00')['rows'][0]['reason']=='OBSERVATION_STALE'
    with pytest.raises(ValueError):b.observe(s,[],7435,'09:14:59')
