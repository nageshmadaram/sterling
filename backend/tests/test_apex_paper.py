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


def test_volatility_runner_uses_only_observed_bids_and_remains_prefix_absorbing():
    from app.engines.apex.adaptive_trail import VolatilityTrail
    config = VolatilityTrail(2,D("2"),D("2"),D("3"))
    quotes = [q(100,"9.95","9.9"),q(200,"11.2","11.1"),
              q(300,"13.1","13"),q(400,"12.5","12.4"),
              q(500,"14.1","14"),q(600,"11.1","11"),q(700,"10.9","10.8")]
    fixed = run(quotes,immediate_target=False)
    adaptive = run(quotes,immediate_target=False,volatility_trail=config)
    assert fixed.status is Status.CLOSED and adaptive.status is Status.CLOSED
    assert fixed.exit == D("13.95")
    assert adaptive.exit == D("10.75")
    assert run(quotes[:6],immediate_target=False,volatility_trail=config).status is Status.UNRESOLVED
    assert run(quotes+[q(800,"50.1","50")],immediate_target=False,
               volatility_trail=config) == adaptive


def test_net_point_protection_is_cost_aware_but_not_a_fill_guarantee():
    quotes = [q(100,"9.95","9.9"),q(200,"11.3","11.25"),
              q(300,"11.15","11.1"),q(400,"10.8","10.7")]
    protected = run(quotes,immediate_target=False,trail_distance=D("2"),protect_net_point=True)
    assert protected.status is Status.CLOSED
    assert protected.net_inr == D("550")
    unprotected = run(quotes,immediate_target=False,trail_distance=D("2"))
    assert unprotected.status is Status.UNRESOLVED


def test_unknown_continuation_is_not_a_confirmed_entry_rejection():
    unknown = run([q(100,"9.95","9.9",continuation=None)])
    assert unknown.status is Status.UNRESOLVED
    assert unknown.reason == "continuation_unavailable"
    assert unknown.entry is None and unknown.net_inr is None
    rejected = run([q(100,"9.95","9.9",continuation=False)])
    assert rejected.status is Status.NO_FILL
    assert rejected.reason == "entry_rejected"
    price_rejected = run([q(100,"10.05","10",continuation=None)])
    assert price_rejected.status is Status.NO_FILL


def test_unknown_continuation_after_entry_preserves_unresolved_exposure():
    result = run([q(100,"9.95","9.9"),q(200,"10.4","10.3",continuation=None),
                  q(300,"11.2","11.1")])
    assert result.status is Status.UNRESOLVED
    assert result.reason == "continuation_unavailable"
    assert result.entry == D("10") and result.net_inr is None


def test_observed_stop_and_already_pending_exit_do_not_require_momentum():
    result = run([q(100,"9.95","9.9"),q(200,"9.1","9",continuation=None),
                  q(300,"8.9","8.8",continuation=None)])
    assert result.status is Status.CLOSED and result.reason == "stop_observed"
    target = run([q(100,"9.95","9.9"),q(200,"11.1","11",continuation=None),
                  q(300,"10.7","10.6",continuation=None)])
    assert target.status is Status.CLOSED and target.reason == "target_observed"
