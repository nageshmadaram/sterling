from dataclasses import replace
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from app.engines.vector.features import Bar
from app.engines.vector.kite_data import Underlying
from app.engines.vector.structure import Closed,Series
from app.engines.vector.provider_history import HistoryBuffer

T=datetime(2026,12,3,9,15,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
GRID=tuple(T+i*M for i in range(10))
BINDING=Underlying("FIXTURE",1,"FIXTURE","STOCK")

def series(n,at):
    rows=tuple(Closed(Bar(t,100,102,98,101,100),at) for t in GRID[:n])
    return Series(rows,M,at,GRID[:n])

def test_bootstrap_does_not_backdate_trigger_but_later_poll_can():
    b=HistoryBuffer(BINDING,M,GRID)
    initial=series(4,T+4*M)
    assert b.ingest(initial).accepted
    assert b.latest_trigger_window(3) is None
    later=series(5,T+5*M)
    result=b.ingest(later)
    assert result.accepted and len(result.new_bars)==1
    pre,trigger=b.latest_trigger_window(3)
    assert pre.as_of==initial.as_of and trigger.known_at==later.as_of
    assert b.series().bars[0].known_at==initial.as_of

def test_bulk_missing_observations_do_not_create_retroactive_entry():
    b=HistoryBuffer(BINDING,M,GRID)
    assert b.ingest(series(4,T+4*M)).accepted
    assert b.ingest(series(6,T+6*M)).accepted
    assert b.latest_trigger_window(3) is None

def test_provider_revision_and_gap_require_rebootstrap():
    b=HistoryBuffer(BINDING,M,GRID)
    assert b.ingest(series(4,T+4*M)).accepted
    later=series(5,T+5*M)
    revised=replace(later,bars=(replace(later.bars[0],
                       bar=replace(later.bars[0].bar,close=100)),)+later.bars[1:])
    assert b.ingest(revised).reason=="PROVIDER_HISTORY_REVISED"
    assert b.series() is None
    assert b.ingest(later).reason=="REBOOTSTRAP_REQUIRED"
    b=HistoryBuffer(BINDING,M,GRID)
    gap=replace(later,bars=later.bars[:1]+later.bars[2:],
                expected_starts=GRID[:1]+GRID[2:5])
    assert not b.ingest(gap).accepted
    assert not b.rebootstrap_transient()


def test_transient_request_failure_rebootstraps_without_retroactive_trigger():
    b=HistoryBuffer(BINDING,M,GRID)
    assert b.ingest(series(4,T+4*M)).accepted
    b.invalidate("PROVIDER_REQUEST_FAILED")
    assert b.rebootstrap_transient()
    assert b.ingest(series(6,T+6*M)).accepted
    assert b.latest_trigger_window(3) is None
    assert b.ingest(series(7,T+7*M)).accepted
    assert b.latest_trigger_window(3) is not None
