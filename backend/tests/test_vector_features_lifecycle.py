from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.engines.vector.features import Bar, regular_25m, sma5, source_rvol
from app.engines.vector.lifecycle import Action, Expansion, Observation, Position, manage

START = datetime(2026, 12, 3, 9, 15, tzinfo=ZoneInfo("Asia/Kolkata"))
MINUTE = timedelta(minutes=1)


def test_regular_bars_and_sma():
    bars = tuple(Bar(START+i*MINUTE, 100+i, 101+i, 99+i, 100+i, None)
                 for i in range(125))
    closed = regular_25m(bars, START+125*MINUTE)
    assert len(closed) == 5
    assert closed[0].open == 100 and closed[0].close == 124
    assert closed[0].volume is None
    assert sma5(closed, START+125*MINUTE) == 174
    assert sma5(closed, START+124*MINUTE) is None
    assert len(regular_25m(bars, START+124*MINUTE)) == 4
    assert len(regular_25m(bars[1:], START+125*MINUTE)) == 4
    assert len(regular_25m(bars+(bars[0],), START+125*MINUTE)) == 4
    assert sma5(closed[:2]+closed[3:]+(replace(closed[-1], start=START+125*MINUTE),),
                START+150*MINUTE) is None


def test_rvol_periods_do_not_substitute():
    assert source_rvol(200, (100,)*20, 20) == 2
    assert source_rvol(200, (100,)*30, 30) == 2
    assert source_rvol(200, (100,)*20, 30) is None
    assert source_rvol(200, (0,)*30, 30) is None


def fixtures():
    p = Position("fixture-signal", "FIXTURE", 123, "CE", "BURST", START, 99, True)
    o = Observation("FIXTURE", START+MINUTE, 101, False, Expansion.STRONG,
                    True, False, True, False)
    return p, o


def test_expansion_exit_directives():
    p,o = fixtures()
    assert manage(p,o).action is Action.MOVE_STOP_TO_ENTRY_REFERENCE
    assert manage(p,replace(o,expansion=Expansion.WEAK)).action is Action.SELL_TO_CLOSE
    assert manage(p,replace(o,expansion=Expansion.NONE)).action is Action.SELL_TO_CLOSE
    assert manage(p,replace(o,can_move_to_entry=None)).action is Action.REVIEW_REQUIRED
    assert manage(p,replace(o,spot=98)).reason == "UNDERLYING_STOP"
    assert manage(p,replace(o,structural_pivot_lost=True)).reason == "PIVOT_LOST"


def test_pe_exit_closes_original_token_and_intraday_deadline():
    p,o = fixtures()
    p = replace(p, option_side="PE", horizon="INTRADAY", underlying_stop=102)
    d = manage(p,replace(o,spot=103))
    assert d.action is Action.SELL_TO_CLOSE and d.option_token == 123
    assert manage(p,replace(o,intraday_exit_deadline=True)).reason == "INTRADAY_SESSION_EXIT"
    assert manage(p,replace(o,underlying="WRONG")).action is Action.REVIEW_REQUIRED
