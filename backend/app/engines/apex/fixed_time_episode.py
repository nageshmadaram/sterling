"""Deterministic research episode transitions for APEX_V2_FIXED_TIME_1.

The caller owns persistence, account admission, direction arbitration and
attempt limits. No state here is an order or permission to send one.
"""
from dataclasses import dataclass, replace
from decimal import Decimal as D
from .fixed_time_reference import POLICY_ID, ResearchPlan, _amount, _floor


@dataclass(frozen=True)
class Episode:
    episode_id: str
    contract_id: str
    side: str
    state: str
    armed_ms: int
    last_bin_ms: int
    chase_ceiling: D
    confirmation_ms: int | None = None
    valid_until_ms: int | None = None
    terminal_ms: int | None = None
    reason: str | None = None


def arm(episode_id, contract_id, side, boundary_ms, plan, tick):
    tick = _amount(tick)
    if (not episode_id or not contract_id or side not in ("CE", "PE")
            or type(boundary_ms) is not int or boundary_ms < 0 or boundary_ms % 1000
            or tick <= 0 or not isinstance(plan, ResearchPlan)
            or plan.policy_id != POLICY_ID or plan.failed_gates):
        raise ValueError("MARKET_QUALIFICATION_REQUIRED")
    ceiling = _floor(plan.entry+max(2*tick, D(".10")*plan.distance), tick)
    return Episode(episode_id, contract_id, side, "ARMED", boundary_ms,
                   boundary_ms, ceiling)


def advance(episode, *, contract_id, side, boundary_ms, plan):
    """Confirmation is on a distinct completed bin; ceiling and window never drift."""
    if episode.state not in ("ARMED", "QUALIFIED"):
        return episode
    if (type(boundary_ms) is not int or boundary_ms % 1000
            or boundary_ms <= episode.last_bin_ms):
        raise ValueError("NEW_COMPLETED_BIN_REQUIRED")

    def end(state, reason):
        return replace(episode, state=state, last_bin_ms=boundary_ms,
                       terminal_ms=boundary_ms, reason=reason)

    if episode.state == "QUALIFIED" and boundary_ms >= episode.valid_until_ms:
        return end("EXPIRED", "OPPORTUNITY_EXPIRED")
    if contract_id != episode.contract_id or side != episode.side:
        return end("INVALIDATED", "CONTRACT_CHANGED")
    if boundary_ms != episode.last_bin_ms + 1000:
        return end("INVALIDATED", "DISCONTINUOUS_HISTORY")
    if (not isinstance(plan, ResearchPlan) or plan.policy_id != POLICY_ID
            or plan.failed_gates or plan.entry > episode.chase_ceiling):
        return end("INVALIDATED", "MARKET_GATE_OR_CHASE_FAILED")
    if episode.state == "ARMED":
        if not 1000 <= boundary_ms-episode.armed_ms <= 3000:
            return end("INVALIDATED", "CONFIRMATION_EXPIRED")
        return replace(episode, state="QUALIFIED", last_bin_ms=boundary_ms,
                       confirmation_ms=boundary_ms, valid_until_ms=boundary_ms+15000)
    return replace(episode, last_bin_ms=boundary_ms)


def admission_deadline(episode, *, decision_ms, quote_valid_until_ms):
    """Temporal upper bound only, not account eligibility or transport authority."""
    if (episode.state != "QUALIFIED" or type(decision_ms) is not int
            or type(quote_valid_until_ms) is not int
            or not episode.confirmation_ms <= decision_ms < episode.valid_until_ms):
        raise ValueError("OPPORTUNITY_NOT_CURRENT")
    deadline = min(decision_ms+1000, episode.valid_until_ms, quote_valid_until_ms)
    if deadline <= decision_ms:
        raise ValueError("ADMISSION_EXPIRED")
    return deadline


def can_rearm(*, now_ms, terminal_ms, consecutive_nonqualifying_bins):
    return (type(now_ms) is int and type(terminal_ms) is int
            and terminal_ms >= 0 and now_ms-terminal_ms >= 30000
            and type(consecutive_nonqualifying_bins) is int
            and consecutive_nonqualifying_bins >= 5)
