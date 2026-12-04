"""Bounded APEX management coordinator.

Not registered as a production worker. All inputs (including quote provider,
policy, broker client and exchange session phase) belong to the trusted
execution owner. Reconcile first, perform at most one canonical write, and
never resume an uncertain transport claim by sending another order.
"""
from dataclasses import dataclass
from decimal import Decimal as D
from app.engines.apex import execution_lifecycle as flow
from app.engines.apex.scanner import _decimal
from app.services import apex_execution_store as store
from app.services import apex_execution_reconciliation as recovery
from app.services import apex_execution_runtime as runtime


@dataclass(frozen=True)
class ManagementPolicy:
    quote_age_ms: int
    exit_working_ms: int
    max_exit_attempts: int
    stop_limit_buffer_ticks: int
    max_protection_attempts: int

    def __post_init__(self):
        for value in (self.quote_age_ms,self.exit_working_ms,
                      self.max_exit_attempts,self.stop_limit_buffer_ticks,self.max_protection_attempts):
            if type(value) is not int or value<=0:
                raise ValueError("explicit positive management limits required")
        if self.quote_age_ms>5000 or self.exit_working_ms>60000 or self.max_exit_attempts>10 or self.max_protection_attempts>20:
            raise ValueError("management policy exceeds bounded envelope")


@dataclass(frozen=True)
class ManagementQuote:
    uid: str
    account_id: str
    exchange: str
    symbol: str
    product: str
    received_ms: int
    exchange_ms: int
    executable_quantity: int
    bid: D

    def __post_init__(self):
        object.__setattr__(self,"bid",_decimal(self.bid))
        for value in (self.received_ms,self.exchange_ms,self.executable_quantity):
            if type(value) is not int or value<=0:
                raise ValueError("positive trusted quote metadata required")
        if self.bid<=0:
            raise ValueError("positive executable bid required")


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    price: D = D(0)


def usable_quote(c,quote,*,now_ms,policy):
    return (isinstance(quote,ManagementQuote)
            and (quote.uid,quote.account_id,quote.exchange,quote.symbol,quote.product)
                == (c.uid,c.account_id,c.exchange,c.symbol,c.product)
            and 0<=now_ms-quote.received_ms<=policy.quote_age_ms
            and 0<=now_ms-quote.exchange_ms<=5000
            and quote.executable_quantity>=c.remaining and quote.bid%c.tick==0)


def _stop_limit(c,policy):
    return max(c.tick,c.stop-c.tick*policy.stop_limit_buffer_ticks)


def decide(c,quote,*,now_ms,market_phase,policy):
    """Pure next-action decision; never uses a quote as a fill."""
    if type(now_ms) is not int or not isinstance(policy,ManagementPolicy):
        raise ValueError("trusted clock and explicit policy required")
    if c.state in {"CLOSED","NO_FILL"}:
        return Decision("DONE","TERMINAL")
    if c.state=="PREPARED":
        return Decision("EXPIRE","ENTRY_DEADLINE") if now_ms>=c.entry_deadline_ms else Decision("WAIT","NOT_DISPATCHED")
    if market_phase!="continuous":
        return Decision("WAIT","MARKET_NOT_CONTINUOUS")
    fresh=usable_quote(c,quote,now_ms=now_ms,policy=policy)
    if c.exit_claim:
        if not c.entry_settled and c.entry_order_id and not c.entry_cancel_claim and now_ms>=c.entry_deadline_ms:
            return Decision("CANCEL_ENTRY","ENTRY_REMAINDER_DURING_EXIT")
        if (c.exit_order_id and not c.exit_cancel_claim and c.exit_started_ms>0
                and now_ms-c.exit_started_ms>=policy.exit_working_ms
                and c.exit_attempts<policy.max_exit_attempts and fresh):
            return Decision("CANCEL_EXIT","BOUNDED_REPRICE")
        return Decision("WAIT","EXIT_RECONCILIATION_REQUIRED")
    if c.protection_claim or c.release_claim:
        if not c.entry_settled and c.entry_order_id and not c.entry_cancel_claim and now_ms>=c.entry_deadline_ms:
            return Decision("CANCEL_ENTRY","ENTRY_DEADLINE_DURING_PROTECTION_RECONCILIATION")
        return Decision("WAIT","PROTECTION_RECONCILIATION_REQUIRED")
    if not c.entry_settled:
        if (c.remaining>0 and not c.protection_id and fresh
                and quote.bid>c.stop and c.protection_attempts<policy.max_protection_attempts):
            return Decision("PROTECT","CONFIRMED_PARTIAL_FILL",_stop_limit(c,policy))
        if c.entry_order_id and not c.entry_cancel_claim and now_ms>=c.entry_deadline_ms:
            return Decision("CANCEL_ENTRY","ENTRY_DEADLINE")
        return Decision("WAIT","ENTRY_RECONCILIATION_REQUIRED")
    if c.remaining<=0:
        return Decision("WAIT","FLATNESS_PROOF_REQUIRED")
    if c.state=="RECOVERY_REQUIRED" and c.protection_id:
        return Decision("WAIT","EXISTING_STOP_REQUIRES_RECONCILIATION")
    exit_due=bool(c.exit_reason) or now_ms>=c.exit_deadline_ms or (fresh and quote.bid<=c.stop)
    if not fresh:
        return Decision("WAIT","FRESH_FULL_QUANTITY_BID_REQUIRED")
    if exit_due:
        if c.exit_attempts>=policy.max_exit_attempts:
            # Preserve any existing protection. Do not manufacture another SELL.
            return Decision("WAIT","EXIT_ATTEMPT_LIMIT_REQUIRES_OPERATOR")
        if c.protection_id:
            return Decision("RELEASE_STOP","EXIT_PENDING")
        return Decision("EXIT","OWNED_RESIDUAL",quote.bid)
    if c.protection_id:
        if not c.protected:
            if c.protection_attempts>=policy.max_protection_attempts:
                return Decision("WAIT","REPLACEMENT_ATTEMPT_LIMIT_PRESERVE_EXISTING_STOP")
            return Decision("RELEASE_STOP","TRAIL_OR_QUANTITY_REPLACEMENT")
        return Decision("WAIT","PROTECTION_ACTIVE")
    if c.state not in {"MANAGING","RECOVERY_REQUIRED"}:
        return Decision("WAIT","RECOVERY_REQUIRED")
    if c.protection_attempts>=policy.max_protection_attempts:
        return Decision("WAIT","PROTECTION_ATTEMPT_LIMIT_REQUIRES_OPERATOR")
    return Decision("PROTECT","NO_VERIFIED_STOP",_stop_limit(c,policy))


def _change(c,transition):
    return store.change(c.uid,c.account_id,c.signal_id,c.revision,transition)


async def cycle(c,client,*,quote_provider,clock,market_phase_provider,policy):
    """Reconcile exact durable IDs before a single management operation.

    Clock, market and full-quantity quote are sampled after broker reads.
    Network failures propagate; the existing durable claims remain fenced.
    Entry dispatch is separate, and is not performed by this recovery loop.
    """
    if not isinstance(policy,ManagementPolicy):
        raise ValueError("explicit management policy required")
    c=store.load(c.uid,c.account_id,c.signal_id)
    if c is None:
        raise ValueError("owned campaign not found")
    recovery.replay_projection_receipts(c)
    if c.state in {"CLOSED","NO_FILL"}:
        return c,Decision("DONE","TERMINAL")
    if c.state!="PREPARED":
        c=await recovery.reconcile_entry(c,client)
        c=await recovery.reconcile_protection(c,client)
        c=await recovery.reconcile_exit(c,client)
    phase=market_phase_provider()
    quote=None
    if phase=="continuous" and c.remaining>0 and c.state not in {"CLOSED","NO_FILL"}:
        quote=await quote_provider(c)
    now=clock()
    phase=market_phase_provider()
    if (phase=="continuous" and c.remaining>0 and c.entry_settled
            and not c.exit_claim and c.state=="MANAGING" and not c.exit_reason
            and usable_quote(c,quote,now_ms=now,policy=policy)
            and quote.received_ms>c.last_quote_ms):
        observed,reason=flow.observe_quote(c,bid=quote.bid,now_ms=now,
                    quote_ms=quote.received_ms,max_age_ms=policy.quote_age_ms)
        c=_change(c,lambda prior:observed)
        # Exit reason was persisted atomically with the quote observation.
    if (c.remaining>0 and c.entry_settled and not c.exit_reason
            and now>=c.exit_deadline_ms and c.state not in {"CLOSED","NO_FILL"}):
        c=_change(c,lambda prior:flow.request_exit(prior,reason="SESSION_EXIT"))
    elif (phase=="continuous" and c.remaining>0 and c.entry_settled and not c.exit_reason
            and usable_quote(c,quote,now_ms=now,policy=policy) and quote.bid<=c.stop):
        c=_change(c,lambda prior:flow.request_exit(prior,reason="STOP_CROSSED"))
    decision=decide(c,quote,now_ms=now,market_phase=phase,policy=policy)
    if decision.action=="EXPIRE":
        c=_change(c,lambda prior:flow.expire_unsent(prior,now_ms=now))
    elif decision.action=="CANCEL_ENTRY":
        c=await runtime.cancel_entry(c,client)
    elif decision.action=="PROTECT":
        c=await runtime.submit_protection(c,client,limit_price=decision.price)
    elif decision.action=="RELEASE_STOP":
        c=await runtime.cancel_protection(c,client)
    elif decision.action=="EXIT":
        c=await runtime.submit_exit(c,client,limit_price=decision.price)
    elif decision.action=="CANCEL_EXIT":
        c=await runtime.cancel_exit(c,client)
    return c,decision
