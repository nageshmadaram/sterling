"""Pure V2 exit decisions for replay/paper and future owned-position adapters.

Inputs are reconciled position facts and validated market observations.
No action here proves a fill, submits an order or activates protection.
The caller must durably deduplicate intents and own reconciliation.
"""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_CEILING
from .fixed_time_reference import POLICY_ID, _amount, _floor


@dataclass(frozen=True)
class ExitContext:
    policy_id: str
    remaining: int
    side: str
    first_fill_ms: int
    now_ms: int
    session_exit_ms: int
    entry_settled: bool
    initial_stop: D
    desired_stop: D
    target: D
    structure: D
    tick: D
    entry_friction: D
    breakeven: D | None
    one_r_bid: D | None
    peak_bid: D | None
    current_bid: D | None  # independently validated residual depth
    stock_bins: tuple  # latest two consecutive valid completed bins, or ()
    momentum_bins: tuple  # latest two consecutive (M5,U5) pairs, or ()
    current_noise: D | None
    one_r_observed: bool
    reconciliation_pending: bool = False
    emergency: bool = False
    management_data_lost: bool = False


@dataclass(frozen=True)
class ExitDecision:
    action: str
    reason: str
    simultaneous_reasons: tuple = ()
    proposed_stop: D | None = None


def decide(c):
    """One ordered decision, with every simultaneously true exit condition.

    The +1R milestone is supplied from the frozen reconciled execution basis.
    A broker stop change is merely proposed; its confirmation is external.
    """
    if c.policy_id != POLICY_ID or c.side not in ("CE","PE"):
        raise ValueError("WRONG_EXIT_POLICY")
    if (type(c.remaining) is not int or c.remaining < 0
            or any(type(x) is not int or x < 0 for x in
                   (c.first_fill_ms,c.now_ms,c.session_exit_ms))
            or c.now_ms < c.first_fill_ms):
        raise ValueError("INVALID_POSITION_OR_CLOCK")
    if c.reconciliation_pending:
        return ExitDecision("RECONCILE", "BROKER_RECONCILIATION_REQUIRED")
    if c.remaining == 0:
        return ExitDecision("NONE", "NO_OWNED_RESIDUAL")
    for x in (c.initial_stop,c.desired_stop,c.target,c.structure,c.tick,c.entry_friction):
        if _amount(x) <= 0:
            raise ValueError("INVALID_FROZEN_EXIT_INPUT")
    if (c.desired_stop < c.initial_stop or c.target <= c.initial_stop
            or any(x%c.tick for x in (c.initial_stop,c.desired_stop,c.target))):
        raise ValueError("INVALID_STOP_OR_PRICE_GRID")
    bid = c.current_bid
    if bid is not None and (_amount(bid)<=0 or bid%c.tick):
        raise ValueError("INVALID_RESIDUAL_BID")
    held = c.now_ms-c.first_fill_ms
    reasons = []
    if c.emergency:
        reasons.append("ACCOUNT_OR_EMERGENCY_EXIT")
    if bid is not None and bid <= c.desired_stop:
        reasons.append("HARD_STOP")
    if len(c.stock_bins)==2:
        prices = tuple(_amount(p) for p in c.stock_bins)
        if all(p<c.structure if c.side=="CE" else p>c.structure for p in prices):
            reasons.append("STRUCTURE_CROSSED")
    if c.now_ms>=c.session_exit_ms:
        reasons.append("SESSION_EXIT")
    if held>=120000:
        reasons.append("HOLD_DEADLINE")
    if held>=10000 and len(c.momentum_bins)==2:
        if all(_amount(m)<=0 and _amount(u)<=0 for m,u in c.momentum_bins):
            reasons.append("MOMENTUM_STALLED")
    if c.entry_settled and bid is not None and bid>=c.target:
        reasons.append("TARGET")
    if reasons:
        return ExitDecision("REQUEST_EXIT", reasons[0], tuple(reasons))
    if c.management_data_lost:
        return ExitDecision("RECOVERY", "MANAGEMENT_DATA_UNAVAILABLE")
    if not c.entry_settled or bid is None:
        return ExitDecision("NONE", "AWAIT_RECONCILED_ENTRY_OR_BID")
    if c.breakeven is None or c.one_r_bid is None or c.peak_bid is None:
        return ExitDecision("NONE", "TRAIL_BASIS_UNAVAILABLE")
    for price in (c.breakeven,c.one_r_bid,c.peak_bid):
        if _amount(price)<=0 or price%c.tick:
            raise ValueError("INVALID_TRAIL_PRICE")
    peak=max(c.peak_bid,bid)
    if not (c.one_r_observed or peak>=c.one_r_bid) or c.current_noise is None:
        return ExitDecision("NONE", "TRAIL_NOT_ELIGIBLE")
    noise=_amount(c.current_noise)
    if noise<0:
        raise ValueError("INVALID_OPTION_NOISE")
    width=(max(4*c.tick,2*c.entry_friction,3*noise)/c.tick).to_integral_value(rounding=ROUND_CEILING)*c.tick
    proposed=max(c.desired_stop,c.breakeven,_floor(peak-width,c.tick))
    if proposed>=bid:
        return ExitDecision("REQUEST_EXIT","TRAIL_AT_OR_ABOVE_BID",("TRAIL_AT_OR_ABOVE_BID",))
    if proposed>c.desired_stop:
        return ExitDecision("PROPOSE_STOP","PROFIT_TRAIL",proposed_stop=proposed)
    return ExitDecision("NONE","RETAIN_STOP")
