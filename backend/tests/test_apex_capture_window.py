import pytest
from datetime import date

from app.engines.apex.capture_window import Window, coverage, parse_window


def test_window_receipts_cover_both_edges_and_interior():
    w = Window("09:20","09:22",10000,"09:21")
    day = date(2026,11,27)
    a,b = w.bounds(day)
    rows = list(range(a,b,5000))
    result = coverage(w,day,rows)
    assert result["window_coverage_matched"] and not result["complete_exchange_coverage"]
    assert result["max_observed_gap_ms"]==5000
    for bad in (rows[3:],rows[:-3],rows[:3]+rows[6:],[],rows+[b],rows+[a]):
        with pytest.raises(ValueError):
            coverage(w,day,bad)


def test_window_parser_and_limits():
    assert parse_window(None) is None
    assert parse_window({"start":"09:20","end":"09:22","max_gap_ms":10000,"entry_end":"09:21"}) == Window("09:20","09:22",10000,"09:21")
    for args in (("09:19","09:22",10000,"09:21"),("09:20","15:16",10000,"09:21"),
                 ("09:20","09:20",10000,"09:20"),("09:20","09:21",30000,"09:21"),
                 ("09:20","09:22",True,"09:21"),("9:20","09:22",10000,"09:21"),
                 ("09:20","09:22",10000,"09:22"),("09:20","09:22",10000,"09:20")):
        with pytest.raises(ValueError):
            Window(*args)


def test_exit_tail_and_start_deadline():
    from datetime import datetime, timedelta
    from app.engines.apex.capture_window import IST
    w = Window("09:20","09:22",10000,"09:21")
    day = date(2026,11,27)
    assert w.bounds(day)[1]-w.entry_cutoff_ms(day)==60000
    w.validate_tail(day,horizon_ms=20000,exit_delay_ms=1000,max_gap_ms=1000)
    with pytest.raises(ValueError,match="tail too short"):
        w.validate_tail(day,horizon_ms=30000,exit_delay_ms=1000,max_gap_ms=1000)
    now = datetime(2026,11,27,9,20,tzinfo=IST)
    w.check_start(day,now)
    w.check_start(day,now+timedelta(seconds=10))
    with pytest.raises(ValueError,match="already missed"):
        w.check_start(day,now+timedelta(seconds=11))
    with pytest.raises(ValueError,match="wrong research start date"):
        w.check_start(day,now+timedelta(days=1))
