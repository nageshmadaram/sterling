from decimal import Decimal as D

import pytest

from app.engines.apex import PricePlan
from app.engines.apex.adaptive_trail import VolatilityTrail
from app.engines.apex.paper import Execution, Policy, Quote, Status, replay


def machine(**changes):
    from dataclasses import replace
    policy = replace(Policy(1000,100,100,1000,250,D("10"),D(".5"),D(".05"),D("100"),True),**changes)
    return Execution(PricePlan(D("10"),D(".05"),D("9")),token=12,epoch=1,
                     signal_ms=0,policy=policy)


def q(t,buy,sell,continuation=True,epoch=1):
    return Quote(12,epoch,t,D(buy),D(sell),continuation)


@pytest.mark.parametrize("changes", [
    {}, {"immediate_target":False},
    {"immediate_target":False,"volatility_trail":VolatilityTrail(2,D("2"),D("2"),D("3"))},
    {"immediate_target":False,"protect_net_point":True},
])
def test_incremental_prefixes_and_batch_replay_agree(changes):
    ex = machine(**changes)
    tape = [q(100,"9.95","9.9"),q(200,"11.2","11.1"),q(300,"13.1","13"),
            q(400,"12.5","12.4"),q(500,"12.4","12.3"),q(600,"10.1","10"),
            q(700,"9.9","9.8"),q(800,"99.1","99")]
    for i,quote in enumerate(tape,1):
        ex.advance(quote)
        assert ex.finish() == replay(ex.plan,token=12,epoch=1,signal_ms=0,
                                     quotes=tape[:i],policy=ex.policy)
    assert ex.terminal is not None
    before = ex.snapshot()
    assert ex.advance(q(900,"1.1","1")) == ex.terminal
    assert ex.snapshot() == before


def test_observed_lifecycle_and_terminal_timestamp():
    ex = machine()
    assert ex.snapshot()["phase"] == "ENTRY_PENDING"
    assert ex.advance(q(100,"9.95","9.9")) is None
    assert ex.snapshot()["phase"] == "OPEN"
    assert ex.snapshot()["entry"] == "10.00"
    assert ex.advance(q(200,"11.1","11")) is None
    assert ex.snapshot()["phase"] == "EXIT_PENDING"
    result = ex.advance(q(300,"10.7","10.6"))
    assert result.status is Status.CLOSED and result.net_inr == D("450")
    assert ex.terminal_ms == 300
    assert ex.snapshot()["phase"] == "CLOSED"


def test_gap_is_unresolved_and_timestamp_is_not_a_fill():
    ex = machine()
    ex.advance(q(100,"9.95","9.9"))
    r = ex.advance(q(500,"11.1","11"))
    assert r.status is Status.UNRESOLVED
    assert r.net_inr is None and ex.terminal_ms == 500


def test_finish_does_not_mutate_waiting_position():
    ex = machine()
    assert ex.finish("worker_stopped").status is Status.UNRESOLVED
    assert ex.snapshot()["phase"] == "ENTRY_PENDING"
    assert ex.advance(q(100,"9.95","9.9")) is None
    assert ex.snapshot()["phase"] == "OPEN"
