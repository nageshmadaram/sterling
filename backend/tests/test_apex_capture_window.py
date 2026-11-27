import pytest
from datetime import date

from app.engines.apex.capture_window import Window, coverage, parse_window


def test_window_receipts_cover_both_edges_and_interior():
    w = Window("09:20","09:21",10000)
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
    assert parse_window({"start":"09:20","end":"09:21","max_gap_ms":10000}) == Window("09:20","09:21",10000)
    for args in (("09:19","09:21",10000),("09:20","15:16",10000),
                 ("09:20","09:20",10000),("09:20","09:21",30000),
                 ("09:20","09:21",True),("9:20","09:21",10000)):
        with pytest.raises(ValueError):
            Window(*args)
