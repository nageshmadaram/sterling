from decimal import Decimal as D

from app.engines.apex import PricePlan
from app.engines.apex.paper import Policy, Quote, Status, replay


def policy(**overrides):
    args = dict(quantity=1000, entry_delay_ms=100, exit_delay_ms=100,
                horizon_ms=1000, max_gap_ms=250, max_entry_price=D("10"),
                trail_distance=D("0.5"), adverse_points=D("0.05"),
                round_trip_cost_inr=D("100"), immediate_target=True)
    args.update(overrides)
    return Policy(**args)


def q(t, buy, sell, *, epoch=1, continuation=True):
    return Quote(12, epoch, t, D(buy), D(sell), continuation)


def run(quotes, **kwargs):
    return replay(PricePlan(D("10"), D("0.05"), D("9")),
                  token=12, epoch=1, signal_ms=0, quotes=quotes,
                  policy=policy(**kwargs))


def test_target_observed_is_not_fill_and_costs_reduce_pnl():
    r = run([q(100, "9.95", "9.9"), q(200, "11.1", "11"),
             q(300, "10.7", "10.6")])
    assert r.status == Status.CLOSED
    assert r.entry == D("10")
    assert r.exit == D("10.55")
    assert r.net_inr == D("450")


def test_gap_after_entry_is_not_a_win_or_realized_loss():
    r = run([q(100, "9.95", "9.9"), q(500, "11.1", "11")])
    assert r.status == Status.UNRESOLVED
    assert r.net_inr is None


def test_entry_price_cap_and_risk_increase():
    r = run([q(100, "10.05", "10")], max_entry_price=D("11"))
    assert r.status == Status.NO_FILL
    assert r.reason == "entry_risk_increased"


def test_disconnect_while_exit_pending():
    r = run([q(100, "9.95", "9.9"), q(200, "11.1", "11"),
             q(300, "11.2", "11.1", epoch=2)])
    assert r.status == Status.UNRESOLVED
    assert r.net_inr is None


def test_stop_gap_can_exceed_planned_loss():
    r = run([q(100, "9.95", "9.9"), q(200, "9.1", "9"),
             q(300, "8.5", "8.4")])
    assert r.status == Status.CLOSED
    assert r.net_inr == D("-1750")


def test_adaptive_policy_can_extend_beyond_one_point():
    r = run([q(100, "9.95", "9.9"), q(200, "11.2", "11.1"),
             q(300, "13.1", "13"), q(400, "12.5", "12.4"),
             q(500, "12.4", "12.3")], immediate_target=False)
    assert r.status == Status.CLOSED
    assert r.gross_points == D("2.25")
    assert r.net_inr == D("2150")


def test_signal_quote_cannot_fill():
    r = run([q(0, "9.95", "9.9")])
    assert r.status == Status.UNRESOLVED


def test_missing_pre_entry_evidence_is_not_a_confirmed_nonfill():
    for quotes in ([], [q(500, "9.95", "9.9")],
                   [q(100, "9.95", "9.9", epoch=2)]):
        result = run(quotes)
        assert result.status is Status.UNRESOLVED
        assert result.entry is None and result.net_inr is None


def test_observed_pre_entry_rejection_remains_confirmed():
    result = run([q(100, "10.05", "10")])
    assert result.status is Status.NO_FILL
    assert result.reason == "entry_rejected"
