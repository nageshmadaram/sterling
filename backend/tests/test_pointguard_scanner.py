from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from app.engines.pointguard.scanner import Contract, Snapshot, assess, rank


def fixtures():
    c = Contract(123, "TEST26DEC100CE", "TEST", "NFO", "NFO-OPT", "CE",
                 date(2026, 12, 29), D("100"), D(".05"), 1000)
    t = {"instrument_token": 123, "mode": "full", "tradable": True,
         "exchange_timestamp": 1000,
         "depth": {"buy": [{"price": 10, "quantity": 1000}],
                   "sell": [{"price": 10.05, "quantity": 1000}]}}
    s = Snapshot(t, 100, 2)
    args = dict(stock_tokens={"TEST": 456}, session_date=date(2026, 11, 27),
                active_epoch=2, now_ms=110, now_unix_ms=1000500,
                max_receipt_age_ms=50, max_exchange_age_ms=1500,
                capital_limit=D("11000"), max_friction_points=D(".20"))
    return c, s, args


def test_candidate_and_rank():
    c, s, args = fixtures()
    x = assess(c, s, **args)
    assert x.capital == D("10050")
    assert x.friction_points == D(".05")
    assert rank([x]) == [x]


@pytest.mark.parametrize("override", [
    {"stock_tokens": {}}, {"active_epoch": 3}, {"now_ms": 151},
    {"now_unix_ms": 1001501}, {"capital_limit": D("10000")},
    {"max_friction_points": D(".01")}, {"min_lot": 1500},
])
def test_reject_candidate(override):
    c, s, args = fixtures()
    args.update(override)
    with pytest.raises(ValueError):
        assess(c, s, **args)


@pytest.mark.parametrize("changes", [
    {"mode": "ltp"}, {"tradable": False}, {"instrument_token": 321},
    {"exchange_timestamp": None}, {"depth": {}},
    {"depth": {"buy": [{"price": 10, "quantity": 999}],
               "sell": [{"price": 10.05, "quantity": 1000}]}},
])
def test_reject_bad_tick(changes):
    c, s, args = fixtures()
    with pytest.raises(ValueError):
        assess(c, replace(s, tick={**s.tick, **changes}), **args)


def test_expiry_day_and_nonstock_segment():
    c, s, args = fixtures()
    for bad in (replace(c, expiry=args["session_date"]),
                replace(c, segment="NFO-FUT")):
        with pytest.raises(ValueError):
            assess(bad, s, **args)
