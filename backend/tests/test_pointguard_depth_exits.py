from decimal import Decimal as D
from dataclasses import replace

import pytest

from app.engines.pointguard import PricePlan
from app.engines.pointguard.depth import Book, Level, estimate_depth
from app.engines.pointguard.exits import Action, decide


def book():
    return Book("NFO:contract", 100, (Level(D("10"), 500), Level(D("9.95"), 1000)),
                (Level(D("10.05"), 500), Level(D("10.10"), 1000)))


def depth(b, **changes):
    args = dict(instrument_id="NFO:contract", quantity=1000, tick=D("0.05"),
                now_ms=120, max_age_ms=50)
    args.update(changes)
    return estimate_depth(b, **args)


def test_full_lot_vwap_not_top_of_book():
    d = depth(book())
    assert d.buy_vwap == D("10.075")
    assert d.sell_vwap == D("9.975")
    assert d.worst_buy == D("10.10")
    assert d.worst_sell == D("9.95")


@pytest.mark.parametrize("changes", [
    {"quantity": 1501}, {"quantity": True}, {"instrument_id": "wrong"},
    {"now_ms": 99}, {"now_ms": 151}, {"tick": D("0")},
])
def test_reject_unusable_snapshot(changes):
    with pytest.raises(ValueError):
        depth(book(), **changes)


@pytest.mark.parametrize("bad", [
    replace(book(), bids=()),
    replace(book(), bids=(Level(D("10.05"), 1000),)),
    replace(book(), bids=(Level(D("10.01"), 1000),)),
    replace(book(), bids=(Level(D("9.95"), 500), Level(D("10"), 1000))),
    replace(book(), asks=(Level(D("NaN"), 1000),)),
])
def test_reject_invalid_books(bad):
    with pytest.raises(ValueError):
        depth(bad)


def exit_at(bid, **changes):
    args = dict(executable_bid=D(bid), high_water=D(bid), previous_stop=D("9"),
                continuation=True, expired=False, trail_distance=D("0.60"))
    args.update(changes)
    return decide(PricePlan(D("10"), D("0.05"), D("9")), **args)


def test_adaptive_exit_and_first_point_lock():
    assert exit_at("10.95").action is Action.HOLD
    assert exit_at("11", immediate_target=True).action is Action.EXIT
    d = exit_at("11.05")
    assert d.action is Action.AMEND_DESIRED_STOP
    assert d.desired_stop == D("11")
    assert exit_at("12.50").desired_stop == D("11.90")
    assert exit_at("11.95", previous_stop=D("11.90")).desired_stop == D("11.90")


def test_exit_priority_and_no_false_protection():
    assert exit_at("8.95", expired=True).reason == "stop_observed"
    assert exit_at("10.5", expired=True).reason == "time_limit"
    assert exit_at("10.5", continuation=False).reason == "continuation_failed"
    assert exit_at("11.20", high_water=D("13")).action is Action.EXIT
    assert exit_at("10.5", previous_stop=D("11")).reason == "stop_observed"
