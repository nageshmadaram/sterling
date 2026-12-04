"""Canonical order requests and journal projections for APEX-owned campaigns.

This is an integration boundary, not a release authorization. APEX remains
outside the production originator allowlist. No API route or background worker
calls this module. The caller must persist each claim before submission and
reconcile the corresponding order through the shared canonical journal.
"""
from decimal import Decimal as D
from app.engines.apex.scanner import _decimal
from app.engines.apex import execution_lifecycle as lifecycle
from app.services.execution_service import ExecutionRequest, RiskApproval, ExposureEffect
from app.services.kite_engine import order_journal

STRATEGY_ID="apex"


def _base(c, signal, side, qty, **kwargs):
    return ExecutionRequest(uid=c.uid,account_id=c.account_id,strategy_id=STRATEGY_ID,
        generation_id=c.generation_id,signal_id=signal,exchange=c.exchange,
        symbol=c.symbol,side=side,quantity=qty,tag="apex",**kwargs)


def entry_request(c, *, available_capital, now_ms):
    available=_decimal(available_capital)
    required=c.limit_price*c.quantity
    if (c.state!="ENTRY_CLAIMED" or not c.entry_claim or c.entry_order_id
            or type(now_ms) is not int or not 0<now_ms<c.entry_deadline_ms
            or available<required):
        raise ValueError("owned fresh entry claim and capital required")
    request=_base(c,c.signal_id,"BUY",c.quantity,
        exposure_effect=ExposureEffect.INCREASE_EXPOSURE,order_type="LIMIT",
        price=float(c.limit_price),capital_required=float(required),
        available_capital=float(available),
        payload={"product":c.product,"intent_type":"ENTRY","apex_claim":c.entry_claim,
                 "apex_entry_deadline_ms":c.entry_deadline_ms,"apex_limit":str(c.limit_price),
                 "stop":float(c.initial_stop),"target":float(c.target)})
    approval=RiskApproval(approval_id=c.entry_claim,uid=c.uid,account_id=c.account_id,
        symbol=c.symbol,side="BUY",quantity=c.quantity,generation_id=c.generation_id,
        strategy_id=STRATEGY_ID,signal_id=c.signal_id,timestamp_ms=now_ms,
        reason="APEX candidate bounded entry plan; canonical admission still required",
        capital_required=float(required),available_capital=float(available))
    return request,approval


def _sell_price(c, price):
    price=_decimal(price)
    if price<=0 or price%c.tick:
        raise ValueError("positive tick-aligned SELL limit required")
    return price


def protection_request(c, *, limit_price):
    """Regular MIS SL-L, never GTT or SL-M; no overlapping protective orders.

    Replacing an existing protection requires proven release first. This
    builder does not supply that proof, and cannot infer it from an ACK.
    """
    limit=_sell_price(c,limit_price)
    if (not c.protection_claim or c.protection_id or c.release_claim
            or c.exit_claim or not 0<c.protection_requested_qty<=c.remaining
            or not 0<limit<=c.protection_requested_stop):
        raise ValueError("exclusive protection placement claim required")
    return _base(c,c.signal_id+":protect:"+c.protection_claim,"SELL",c.protection_requested_qty,
        exposure_effect=ExposureEffect.REDUCE_EXPOSURE,order_type="SL",
        price=float(limit),trigger_price=float(c.protection_requested_stop),
        payload={"product":c.product,"intent_type":"APEX_PROTECTION",
                 "apex_claim":c.protection_claim,"apex_limit":str(limit),
                 "apex_trigger":str(c.protection_requested_stop)})


def exit_request(c, *, limit_price):
    limit=_sell_price(c,limit_price)
    if (c.state!="EXIT_CLAIMED" or not c.exit_claim or c.exit_order_id
            or c.protection_id or c.protection_claim or c.release_claim
            or not c.entry_settled or c.exit_requested_qty!=c.remaining
            or c.remaining<=0):
        raise ValueError("exclusive settled exit claim required")
    return _base(c,c.signal_id+":exit:"+c.exit_claim,"SELL",c.remaining,
        exposure_effect=ExposureEffect.REDUCE_EXPOSURE,order_type="LIMIT",
        price=float(limit),payload={"product":c.product,"intent_type":"EXIT",
                                    "apex_claim":c.exit_claim,"apex_limit":str(limit)})


def intent_key(c, *, side, signal):
    return order_journal.make_key(uid=c.uid,account_id=c.account_id,
        strategy_id=STRATEGY_ID,generation_id=c.generation_id,signal_id=signal,
        exchange=c.exchange,symbol=c.symbol,side=side)


def _verify(c, intent, *, side, signal, qty, claim):
    expected=(c.uid,c.account_id,STRATEGY_ID,c.generation_id,signal,c.exchange,
              c.symbol,side,qty)
    actual=(intent.uid,intent.account_id,intent.strategy_id,intent.generation_id,
            intent.signal_id,intent.exchange,intent.symbol,intent.side,intent.quantity)
    if (actual!=expected or intent.intent_key!=intent_key(c,side=side,signal=signal)
            or intent.payload.get("product")!=c.product
            or intent.payload.get("apex_claim")!=claim
            or intent.reconciliation_required):
        raise ValueError("canonical intent ownership or reconciliation conflict")


def _cumulative(intent):
    return dict(cumulative_qty=intent.filled_quantity,
                cumulative_value=_decimal(intent.filled_value),
                settled=intent.state in order_journal.TERMINAL)


def entry_from_intent(c,intent):
    """Recover an existing order from its exact canonical journal identity.

    No missing-order assumption. A terminal pre-send rejection with no
    order ID is handled only by explicit broker/transport reconciliation.
    """
    if not c.entry_claim:
        raise ValueError("entry claim required")
    _verify(c,intent,side="BUY",signal=c.signal_id,qty=c.quantity,claim=c.entry_claim)
    if not intent.order_id:
        return c
    if not c.entry_order_id:
        c=lifecycle.acknowledge_entry(c,claim=c.entry_claim,order_id=intent.order_id)
        # Store CAS applies one transition at a time. Persist the order ID
        # first; replay the same durable observation to project quantities.
        return c
    return lifecycle.entry_fact(c,order_id=intent.order_id,**_cumulative(intent))


def exit_from_intent(c,intent):
    if not c.exit_claim:
        raise ValueError("exit claim required")
    if c.exit_claim.startswith("trigger:"):
        # For regular stop-limit protection the protective order itself is
        # the SELL child; the original claim is retained in the journal.
        signal=intent.signal_id
        claim=intent.payload.get("apex_claim")
        if (not isinstance(claim,str) or not claim
                or signal!=c.signal_id+":protect:"+claim
                or c.exit_claim!="trigger:"+str(intent.order_id)
                or c.exit_order_id!=intent.order_id):
            raise ValueError("protective exit identity conflict")
    else:
        claim=c.exit_claim
        signal=c.signal_id+":exit:"+claim
    _verify(c,intent,side="SELL",signal=signal,qty=c.exit_requested_qty,claim=claim)
    if not intent.order_id:
        return c
    if not c.exit_order_id:
        return lifecycle.acknowledge_exit(c,claim=c.exit_claim,order_id=intent.order_id)
    return lifecycle.exit_fact(c,order_id=intent.order_id,**_cumulative(intent))
