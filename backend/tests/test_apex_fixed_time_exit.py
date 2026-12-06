"""Ordered V2 exit decisions, independent of venue side effects."""
from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.engines.apex.fixed_time_exit import ExitContext, decide
from app.engines.apex.fixed_time_reference import POLICY_ID


def context(**changes):
    c = ExitContext(
        policy_id=POLICY_ID, remaining=500, side="CE",
        first_fill_ms=1000, now_ms=11000, session_exit_ms=999999,
        entry_settled=True, initial_stop=D("98.70"), desired_stop=D("98.70"),
        target=D("102.95"), structure=D("999.95"), tick=D(".05"),
        entry_friction=D(".55"), breakeven=D("100.40"), one_r_bid=D("102.10"),
        peak_bid=D("100.20"), current_bid=D("100.20"),
        stock_bins=(), momentum_bins=(), current_noise=D(".20"), one_r_observed=False)
    return replace(c, **changes)


@pytest.mark.parametrize("side,prices", [
    ("CE",(D("999.90"), D("999.85"))),
    ("PE",(D("1000.00"), D("1000.05"))),
])
def test_structure_requires_two_strict_crosses(side, prices):
    assert decide(context(side=side, stock_bins=prices)).reason == "STRUCTURE_CROSSED"
    assert decide(context(side=side, stock_bins=(D("999.95"),prices[1]))).action == "NONE"
    assert decide(context(side=side, stock_bins=prices[:1])).action == "NONE"


def test_hard_stop_remains_available_without_stock_and_unsettled_trail_basis():
    d = decide(context(current_bid=D("98.70"), entry_settled=False,
                       breakeven=None, one_r_bid=None, peak_bid=None,
                       management_data_lost=True))
    assert d.action == "REQUEST_EXIT"
    assert d.reason == "HARD_STOP"


def test_multiple_reasons_one_ordered_decision():
    d = decide(context(current_bid=D("98.65"), stock_bins=(D("999.90"),D("999.85")),
                       now_ms=121000, session_exit_ms=121000))
    assert d.action == "REQUEST_EXIT"
    assert d.reason == "HARD_STOP"
    assert d.simultaneous_reasons == ("HARD_STOP","STRUCTURE_CROSSED","SESSION_EXIT","HOLD_DEADLINE")


def test_hold_deadline_uses_first_fill_and_momentum_requires_ten_seconds():
    assert decide(context(now_ms=120999)).action == "NONE"
    assert decide(context(now_ms=121000)).reason == "HOLD_DEADLINE"
    moves = ((D(0),D(0)), (D("-.1"),D("-.0001")))
    assert decide(context(now_ms=10999,momentum_bins=moves)).action == "NONE"
    assert decide(context(now_ms=11000,momentum_bins=moves)).reason == "MOMENTUM_STALLED"


def test_target_is_request_not_fill_and_trail_is_only_proposed():
    assert decide(context(current_bid=D("102.95"))).action == "REQUEST_EXIT"
    d = decide(context(current_bid=D("102.20"),peak_bid=D("102.20")))
    assert d.action == "PROPOSE_STOP" and d.proposed_stop == D("101.10")
    assert decide(context(current_bid=D("101.10"),peak_bid=D("102.20"))).reason == "TRAIL_AT_OR_ABOVE_BID"
    assert decide(context(current_bid=D("102.20"),peak_bid=D("102.20"),current_noise=None)).action == "NONE"
    assert decide(context(current_bid=D("102.20"),peak_bid=D("102.20"),desired_stop=D("101.20"))).action == "NONE"


def test_broker_reconciliation_precedes_new_effect():
    d = decide(context(current_bid=D("98.70"), reconciliation_pending=True))
    assert d.action == "RECONCILE"
    assert decide(context(remaining=0)).action == "NONE"
    assert decide(context(current_bid=None, management_data_lost=True)).action == "RECOVERY"
