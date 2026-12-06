"""Non-authorizing V2 budget evaluation.

The canonical execution owner must still atomically reserve capital/exposure,
verify current account controls and revalidate before any transport. This
function is for explaining the account-specific plan, not a reservation.
"""
from dataclasses import dataclass
from decimal import Decimal as D
from .fixed_time_reference import POLICY_ID, ResearchPlan


@dataclass(frozen=True)
class BudgetSnapshot:
    account_scope: str
    as_of_ms: int
    valid_until_ms: int
    available_cash_after_reservations: D | None
    cash_buffer: D | None
    entry_charge_reserve: D | None
    per_trade_stop_budget: D | None
    per_trade_premium_budget: D | None
    aggregate_stop_budget: D | None
    aggregate_premium_budget: D | None
    existing_reserved_stop: D | None
    existing_reserved_premium: D | None
    daily_loss: D | None
    daily_loss_limit: D | None
    existing_apex_exposure: bool | None
    existing_underlying_exposure: bool | None
    concentration_permitted: bool | None
    settlement_margin_sufficient: bool | None
    authority_permitted: bool | None


@dataclass(frozen=True)
class BudgetDecision:
    state: str
    failed_gates: tuple
    quantity: int
    minimum_cash_required: D | None


def evaluate(plan, snapshot, *, account_scope, now_ms, exchange_lot):
    """All known failures remain visible; unknown required evidence blocks."""
    if not isinstance(plan, ResearchPlan) or plan.policy_id != POLICY_ID:
        raise ValueError("WRONG_POLICY")
    if not isinstance(snapshot, BudgetSnapshot):
        raise ValueError("ACCOUNT_SNAPSHOT_REQUIRED")
    failed = list(plan.failed_gates)
    if not account_scope or snapshot.account_scope != account_scope:
        return BudgetDecision("BLOCKED", ("ACCOUNT_SCOPE_MISMATCH",), 0, None)
    if (any(type(x) is not int for x in (now_ms,snapshot.as_of_ms,snapshot.valid_until_ms))
            or not 0<=snapshot.as_of_ms<=now_ms<snapshot.valid_until_ms):
        failed.append("ACCOUNT_SNAPSHOT_STALE")
    if type(exchange_lot) is not int or exchange_lot<=0 or plan.quantity!=exchange_lot:
        failed.append("EXACTLY_ONE_LOT_REQUIRED")

    def amount(name, *, signed=False):
        v=getattr(snapshot,name)
        if not isinstance(v,D) or not v.is_finite() or (not signed and v<0):
            failed.append("UNKNOWN_"+name.upper())
            return None
        return v

    def exceeds(required,limit,code):
        if required is not None and limit is not None and required>limit:
            failed.append(code)

    cash=amount("available_cash_after_reservations")
    buffer=amount("cash_buffer")
    charges=amount("entry_charge_reserve")
    required=(plan.entry*plan.quantity+charges+buffer
              if charges is not None and buffer is not None else None)
    exceeds(required,cash,"INSUFFICIENT_CASH")
    exceeds(plan.planned_loss,amount("per_trade_stop_budget"),"STOP_BUDGET_EXCEEDED")
    exceeds(plan.premium_zero_loss,amount("per_trade_premium_budget"),"PREMIUM_BUDGET_EXCEEDED")
    stop_used=amount("existing_reserved_stop")
    premium_used=amount("existing_reserved_premium")
    exceeds(None if stop_used is None else stop_used+plan.planned_loss,
            amount("aggregate_stop_budget"),"AGGREGATE_STOP_BUDGET_EXCEEDED")
    exceeds(None if premium_used is None else premium_used+plan.premium_zero_loss,
            amount("aggregate_premium_budget"),"AGGREGATE_PREMIUM_BUDGET_EXCEEDED")
    loss=amount("daily_loss",signed=True)
    loss_limit=amount("daily_loss_limit")
    if loss is not None and loss_limit is not None and loss>=loss_limit:
        failed.append("DAILY_LOSS_LIMIT_REACHED")

    for name,expected,reason in (
        ("existing_apex_exposure",False,"APEX_EXPOSURE_EXISTS"),
        ("existing_underlying_exposure",False,"UNDERLYING_EXPOSURE_EXISTS"),
        ("concentration_permitted",True,"CONCENTRATION_LIMIT"),
        ("settlement_margin_sufficient",True,"SETTLEMENT_MARGIN_INSUFFICIENT"),
        ("authority_permitted",True,"ACCOUNT_AUTHORITY_BLOCKED"),
    ):
        v=getattr(snapshot,name)
        if type(v) is not bool:
            failed.append("UNKNOWN_"+name.upper())
        elif v is not expected:
            failed.append(reason)
    # Even a passing snapshot must never be presented as a durable admission.
    return BudgetDecision("BLOCKED" if failed else "BUDGET_CHECK_PASSED",
                          tuple(failed),0 if failed else plan.quantity,required)
