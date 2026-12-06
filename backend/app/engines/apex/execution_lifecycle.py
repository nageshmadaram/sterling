"""Pure owned execution lifecycle. No transport or production authorization.

Only an execution owner may supply broker-verified facts. Quote observations
are never fills, and request acknowledgements are never protection evidence.
Every outbound effect must first be durably claimed, then reconciled by its
identity. An unresolved claim is not a retry permission.
"""
from dataclasses import dataclass, replace
from decimal import Decimal as D, ROUND_FLOOR
from .scanner import _decimal
from . import ceil_tick


@dataclass(frozen=True)
class Campaign:
    uid: str
    account_id: str
    signal_id: str
    generation_id: str
    symbol: str
    exchange: str
    product: str
    quantity: int
    limit_price: D
    initial_stop: D
    tick: D
    target: D
    cost_points: D
    trail_distance: D
    entry_deadline_ms: int
    exit_deadline_ms: int
    revision: int = 0
    state: str = "PREPARED"
    entry_claim: str = ""
    entry_order_id: str = ""
    entry_cancel_claim: str = ""
    bought: int = 0
    buy_value: D = D(0)
    entry_settled: bool = False
    stop: D = D(0)
    peak: D = D(0)
    last_quote_ms: int = 0
    protection_claim: str = ""
    protection_attempts: int = 0
    protection_requested_qty: int = 0
    protection_requested_stop: D = D(0)
    protection_order_claim: str = ""
    protection_id: str = ""
    release_claim: str = ""
    protection_qty: int = 0
    protected_stop: D = D(0)
    exit_claim: str = ""
    exit_cancel_claim: str = ""
    exit_reason: str = ""
    exit_attempts: int = 0
    exit_started_ms: int = 0
    exit_order_id: str = ""
    sold: int = 0
    sell_value: D = D(0)
    exit_base_qty: int = 0
    exit_base_value: D = D(0)
    exit_requested_qty: int = 0
    error: str = ""
    projection_receipts: tuple = ()

    @property
    def management_policy_id(self):
        # This is the existing owned quote-only execution contract, NOT the
        # C5 research preview (which also evaluates underlying structure).
        # Derive from this frozen lifecycle implementation; do not add or
        # backfill a field into the strict historical campaign schema.
        return "apex-c5-owned-mis-v1"

    @property
    def remaining(self):
        return self.bought-self.sold

    @property
    def protected(self):
        return (self.remaining>0 and bool(self.protection_id)
                and self.protection_qty==self.remaining
                and self.protected_stop>=self.stop
                and not self.protection_claim and not self.release_claim and not self.exit_claim)

    def __post_init__(self):
        receipts=tuple(tuple(r) for r in self.projection_receipts)
        if (any(len(r)!=2 or not isinstance(r[0],str) or not r[0]
                or type(r[1]) is not int or r[1]<=0 for r in receipts)
                or len({r[0] for r in receipts})!=len(receipts)):
            raise ValueError("invalid projection receipts")
        object.__setattr__(self,"projection_receipts",receipts)
        if not all(isinstance(v,str) and v.strip() and v==v.strip() for v in
                   (self.uid,self.account_id,self.signal_id,self.generation_id,self.symbol)):
            raise ValueError("owned campaign identity required")
        if self.exchange!="NFO" or self.product!="MIS":
            raise ValueError("stock-option intraday campaign required")
        for name in ("quantity","revision","bought","sold","protection_qty",
                     "exit_base_qty","exit_requested_qty","protection_requested_qty","protection_attempts","exit_attempts","exit_started_ms","entry_deadline_ms",
                     "exit_deadline_ms","last_quote_ms"):
            x=getattr(self,name)
            if type(x) is not int or x<0:
                raise ValueError("invalid campaign quantity or clock")
        for name in ("limit_price","initial_stop","tick","target","cost_points",
                     "trail_distance","buy_value","sell_value","stop","peak",
                     "protected_stop","exit_base_value","protection_requested_stop"):
            x=_decimal(getattr(self,name))
            if x<0:
                raise ValueError("negative campaign amount")
            object.__setattr__(self,name,x)
        if (not 0<self.initial_stop<self.limit_price<self.target or self.tick<=0
                or self.cost_points<=0 or self.trail_distance<=0
                or not 0<=self.sold<=self.bought<=self.quantity
                or self.quantity<=0 or self.entry_deadline_ms>=self.exit_deadline_ms
                or any(v%self.tick for v in (self.limit_price,self.initial_stop,self.target,self.stop,self.protected_stop))
                or self.protection_qty>self.quantity or self.protection_requested_qty>self.quantity
                or self.exit_base_qty>self.sold
                or self.exit_base_value>self.sell_value
                or self.exit_requested_qty>self.quantity-self.exit_base_qty
                or bool(self.bought)!=bool(self.buy_value)
                or bool(self.sold)!=bool(self.sell_value)
                or type(self.entry_settled) is not bool):
            raise ValueError("campaign invariant failed")
        if self.state not in {"PREPARED","ENTRY_CLAIMED","ENTRY_WORKING","MANAGING",
                              "EXIT_CLAIMED","EXIT_WORKING","RECOVERY_REQUIRED","CLOSED","NO_FILL"}:
            raise ValueError("invalid campaign state")
        if self.state in {"CLOSED","NO_FILL"} and (
                self.remaining or not self.entry_settled or self.protection_id
                or self.protection_claim or self.release_claim or self.exit_claim
                or self.entry_cancel_claim or self.exit_cancel_claim):
            raise ValueError("terminal campaign still owns unresolved effects")


def new_campaign(plan, *, uid, account_id, tick, cost_points, trail_distance, exit_deadline_ms):
    return Campaign(uid,account_id,plan.signal_id,plan.generation_id,plan.symbol,
                    plan.exchange,plan.product,plan.quantity,plan.limit_price,
                    plan.initial_stop,_decimal(tick),plan.target,_decimal(cost_points),
                    _decimal(trail_distance),plan.valid_until_ms,exit_deadline_ms,
                    stop=plan.initial_stop)


def _change(c, **fields):
    return replace(c,revision=c.revision+1,**fields)


def claim_entry(c, *, claim, now_ms):
    if (c.state!="PREPARED" or c.entry_claim or not claim
            or type(now_ms) is not int or not 0<now_ms<c.entry_deadline_ms):
        raise ValueError("entry already consumed or expired")
    return _change(c,state="ENTRY_CLAIMED",entry_claim=claim)


def expire_unsent(c, *, now_ms):
    if (c.state!="PREPARED" or c.entry_claim or type(now_ms) is not int
            or now_ms<c.entry_deadline_ms):
        raise ValueError("only an expired unclaimed plan can be retired")
    return _change(c,state="NO_FILL",entry_settled=True)


def refuse_unsent(c, *, claim):
    """Only an explicit definitive pre-send refusal, never missing evidence."""
    if (c.state not in {"ENTRY_CLAIMED","RECOVERY_REQUIRED"}
            or not c.entry_claim or claim!=c.entry_claim or c.entry_order_id or c.bought):
        raise ValueError("definitive unsent entry claim required")
    return _change(c,state="NO_FILL",entry_settled=True,error="")


def acknowledge_entry(c, *, claim, order_id):
    if c.state not in {"ENTRY_CLAIMED","RECOVERY_REQUIRED"} or not c.entry_claim or claim!=c.entry_claim or not order_id:
        raise ValueError("entry acknowledgement identity mismatch")
    if c.entry_order_id and c.entry_order_id!=order_id:
        raise ValueError("conflicting entry identity")
    return _change(c,state="ENTRY_WORKING",entry_order_id=order_id,error="")


def claim_entry_cancel(c, *, claim):
    if (not claim or not c.entry_order_id or c.entry_settled
            or c.entry_cancel_claim or c.state in {"CLOSED","NO_FILL"}):
        raise ValueError("working owned entry required for cancellation")
    return _change(c,entry_cancel_claim=claim)


def uncertain(c, reason):
    if c.state in {"CLOSED","NO_FILL"} or not reason:
        raise ValueError("cannot quarantine terminal campaign")
    return _change(c,state="RECOVERY_REQUIRED",error=str(reason))


def entry_fact(c, *, order_id, cumulative_qty, cumulative_value, settled):
    """Project cumulative canonical-journal fill evidence, not response ACK."""
    value=_decimal(cumulative_value)
    if (not c.entry_order_id or c.entry_order_id!=order_id
            or type(cumulative_qty) is not int or type(settled) is not bool
            or not c.bought<=cumulative_qty<=c.quantity or value<c.buy_value
            or (c.entry_settled and (not settled or cumulative_qty!=c.bought or value!=c.buy_value))
            or (cumulative_qty==c.bought and value!=c.buy_value)
            or (cumulative_qty>c.bought and not 0<value-c.buy_value<=c.limit_price*(cumulative_qty-c.bought))):
        raise ValueError("entry evidence conflict")
    if cumulative_qty==c.bought and value==c.buy_value and settled==c.entry_settled:
        return c
    state="MANAGING" if cumulative_qty else "NO_FILL" if settled else "ENTRY_WORKING"
    if c.exit_claim or c.sold or c.state=="RECOVERY_REQUIRED":
        state="RECOVERY_REQUIRED"
        if (settled and cumulative_qty==c.sold and not c.protection_id
                and not c.protection_claim and not c.release_claim and not c.exit_claim):
            state="CLOSED" if cumulative_qty else "NO_FILL"
    return _change(c,bought=cumulative_qty,buy_value=value,entry_settled=settled,state=state,
                   entry_cancel_claim="" if settled else c.entry_cancel_claim)


def claim_protection(c, *, claim):
    if (not claim or c.remaining<=0 or c.protected or not c.entry_order_id
            or c.protection_id or c.protection_claim or c.release_claim or c.exit_claim
            or c.state not in {"MANAGING","RECOVERY_REQUIRED"}):
        raise ValueError("protection claim requires settled owned residual")
    return _change(c,protection_claim=claim,protection_attempts=c.protection_attempts+1,
                   protection_requested_qty=c.remaining,
                   protection_requested_stop=c.stop)


def protection_fact(c, *, claim, protection_id, quantity, stop):
    """Caller must verify ACTIVE broker order, exact account/product/side/qty/stop."""
    stop=_decimal(stop)
    if (not c.protection_claim or claim!=c.protection_claim or not protection_id
            or type(quantity) is not int or quantity!=c.protection_requested_qty
            or not 0<quantity<=c.remaining or stop!=c.protection_requested_stop
            or (c.protection_id and c.protection_id!=protection_id)):
        raise ValueError("protection proof conflict")
    return _change(c,protection_claim="",protection_id=protection_id,
                   protection_order_claim=claim,protection_requested_qty=0,
                   protection_requested_stop=D(0),protection_qty=quantity,protected_stop=stop,
                   state=c.state,error=c.error)


def observe_quote(c, *, bid, now_ms, max_age_ms, quote_ms):
    """Return updated desired stop and exit reason; does not imply broker fill."""
    bid=_decimal(bid)
    if (c.state!="MANAGING" or not c.entry_settled or c.remaining<=0
            or type(now_ms) is not int or type(quote_ms) is not int or type(max_age_ms) is not int
            or not 0<=now_ms-quote_ms<=max_age_ms or quote_ms<=c.last_quote_ms
            or bid<=0 or bid%c.tick):
        raise ValueError("fresh sequential management quote required")
    peak=max(c.peak,bid)
    if now_ms>=c.exit_deadline_ms or bid<=c.stop:
        reason="SESSION_EXIT" if now_ms>=c.exit_deadline_ms else "STOP_CROSSED"
        return _change(c,peak=peak,last_quote_ms=quote_ms,exit_reason=c.exit_reason or reason), reason
    target=max(c.target,ceil_tick(c.buy_value/c.bought+D(1)+c.cost_points,c.tick))
    stop=c.stop
    if peak>=target and not c.protection_claim:
        proposed=max(target,((peak-c.trail_distance)/c.tick).to_integral_value(rounding=ROUND_FLOOR)*c.tick)
        stop=max(stop,proposed)
    if bid<=stop:
        # Cannot place a stop at/above the observed bid; require an owned exit.
        return _change(c,peak=peak,last_quote_ms=quote_ms,
                       exit_reason=c.exit_reason or "PROFIT_FLOOR_CROSSED"), "PROFIT_FLOOR_CROSSED"
    return _change(c,peak=peak,last_quote_ms=quote_ms,stop=stop), None


def protection_cancelled_before_active(c, *, claim):
    """Broker-proven terminal zero-fill SL; not a missing acknowledgement."""
    if not c.protection_claim or claim!=c.protection_claim or c.protection_id:
        raise ValueError("protection claim conflict")
    return _change(c,protection_claim="",protection_requested_qty=0,
                   protection_requested_stop=D(0),state="MANAGING" if c.entry_settled else "RECOVERY_REQUIRED")


def protection_fired_before_active(c, *, claim, order_id, quantity, now_ms=0):
    """An SL may execute before its first active-state observation."""
    if (not c.protection_claim or claim!=c.protection_claim or not order_id
            or c.protection_id or c.exit_claim or type(quantity) is not int
            or quantity!=c.protection_requested_qty or not 0<quantity<=c.remaining):
        raise ValueError("unconfirmed protective order identity conflict")
    return _change(c,protection_claim="",protection_requested_qty=0,
                   protection_requested_stop=D(0),protection_order_claim=claim,
                   exit_claim="trigger:"+order_id,exit_order_id=order_id,state="EXIT_WORKING",
                   exit_cancel_claim="",exit_reason=c.exit_reason or "PROTECTION_TRIGGERED",
                   exit_attempts=c.exit_attempts+1,exit_started_ms=now_ms,
                   exit_base_qty=c.sold,exit_base_value=c.sell_value,exit_requested_qty=quantity)


def claim_protection_release(c, *, claim):
    if (not claim or not c.protection_id or c.protection_claim or c.release_claim
            or c.exit_claim or not c.entry_settled):
        raise ValueError("release requires owned settled protection")
    return _change(c,release_claim=claim)


def release_protection_fact(c, *, claim, protection_id):
    """Only after cancellation is confirmed and no trigger child exists."""
    if (not c.release_claim or claim!=c.release_claim or not c.protection_id
            or protection_id!=c.protection_id or c.protection_claim):
        raise ValueError("protection release identity mismatch")
    return _change(c,protection_id="",protection_qty=0,protected_stop=D(0),
                   protection_order_claim="",release_claim="")


def triggered_exit_fact(c, *, protection_id, child_order_id, quantity, now_ms=0):
    """Transfer an independently verified fired broker stop to exit ownership.

    Caller verifies the trigger and child identity before invoking this
    transition. A working child retains exclusive SELL ownership.
    """
    if (not c.protection_id or protection_id!=c.protection_id or child_order_id!=protection_id
            or c.protection_claim or c.exit_claim
            or type(quantity) is not int or quantity!=c.protection_qty
            or not 0<quantity<=c.remaining):
        raise ValueError("triggered child identity or quantity conflict")
    return _change(c,protection_id="",protection_qty=0,protected_stop=D(0),
                   release_claim="",exit_claim="trigger:"+str(protection_id),
                   exit_order_id=child_order_id,state="EXIT_WORKING",
                   exit_cancel_claim="",exit_reason=c.exit_reason or "PROTECTION_TRIGGERED",
                   exit_attempts=c.exit_attempts+1,exit_started_ms=now_ms,
                   exit_base_qty=c.sold,exit_base_value=c.sell_value,exit_requested_qty=quantity)


def session_exit_due(c, *, now_ms):
    return (type(now_ms) is int and now_ms>=c.exit_deadline_ms
            and c.entry_settled and c.remaining>0)

def request_exit(c, *, reason):
    """Persist exit intent before cancelling an existing protective order."""
    allowed={"SESSION_EXIT","STOP_CROSSED","PROFIT_FLOOR_CROSSED",
             "STRUCTURE_INVALIDATED","HORIZON_EXIT","PROTECTION_TRIGGERED"}
    if reason not in allowed or c.remaining<=0 or c.state in {"CLOSED","NO_FILL"}:
        raise ValueError("invalid exit intent")
    return c if c.exit_reason else _change(c,exit_reason=reason)


def claim_exit(c, *, claim, now_ms=0):
    if (c.state not in {"MANAGING","RECOVERY_REQUIRED"} or not claim or not c.entry_settled
            or c.remaining<=0 or c.protection_id or c.protection_claim or c.release_claim or c.exit_claim):
        raise ValueError("exit requires settled owned residual and released protection")
    return _change(c,state="EXIT_CLAIMED",exit_claim=claim,exit_order_id="",
                   exit_cancel_claim="",exit_attempts=c.exit_attempts+1,exit_started_ms=now_ms,
                   exit_base_qty=c.sold,exit_base_value=c.sell_value,exit_requested_qty=c.remaining)


def claim_exit_cancel(c, *, claim):
    if (not claim or not c.exit_claim or not c.exit_order_id or c.exit_cancel_claim
            or c.state not in {"EXIT_WORKING","RECOVERY_REQUIRED"}):
        raise ValueError("working owned exit required for cancellation")
    return _change(c,exit_cancel_claim=claim)


def acknowledge_exit(c, *, claim, order_id):
    if (not c.exit_claim or claim!=c.exit_claim or not order_id
            or (c.exit_order_id and c.exit_order_id!=order_id)):
        raise ValueError("exit acknowledgement identity mismatch")
    return _change(c,state="EXIT_WORKING",exit_order_id=order_id)


def exit_fact(c, *, order_id, cumulative_qty, cumulative_value, settled):
    value=_decimal(cumulative_value)
    if (not c.exit_claim or not c.exit_order_id or order_id!=c.exit_order_id
            or type(cumulative_qty) is not int or type(settled) is not bool
            or not 0<=cumulative_qty<=c.exit_requested_qty
            or cumulative_qty+c.exit_base_qty<c.sold or cumulative_qty+c.exit_base_qty>c.bought
            or value+c.exit_base_value<c.sell_value
            or ((cumulative_qty+c.exit_base_qty==c.sold)!=(value+c.exit_base_value==c.sell_value))
            or bool(cumulative_qty)!=bool(value)):
        raise ValueError("exit evidence conflict")
    sold=c.exit_base_qty+cumulative_qty
    fields=dict(sold=sold,sell_value=c.exit_base_value+value)
    if settled:
        fields.update(exit_claim="",exit_cancel_claim="",state=("CLOSED" if sold==c.bought else "MANAGING")
                      if c.entry_settled else "RECOVERY_REQUIRED",error="")
    if all(getattr(c,k)==v for k,v in fields.items()):
        return c
    return _change(c,**fields)


def with_projection_receipt(old,new,*,intent_key,projection_version):
    """Atomically persist the proof needed to replay a journal projection ACK."""
    if not intent_key or type(projection_version) is not int or projection_version<=0:
        raise ValueError("invalid projection identity")
    receipts=dict(new.projection_receipts)
    if receipts.get(intent_key,0)>projection_version:
        raise ValueError("projection version regression")
    if receipts.get(intent_key)==projection_version:
        return new
    receipts[intent_key]=projection_version
    return replace(new,revision=old.revision+1,
                   projection_receipts=tuple(sorted(receipts.items())))
