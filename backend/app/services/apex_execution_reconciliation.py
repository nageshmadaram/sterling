"""Read broker order evidence and replay APEX ownership without submitting orders.

The canonical journal owns the broker order ID and cumulative observations;
the signed ledger owns inventory arithmetic; APEX owns campaign projection.
An interrupted projection can be repeated, never resubmitted.
"""
import time
from app.engines.apex import execution_lifecycle as flow
from app.engines.apex.scanner import _decimal
from app.services import apex_execution_store as store
from app.services import apex_execution_transport as transport
from app.services.apex_execution_runtime import _owned
from app.services.canonical_fill_reconciliation import _validated_snapshot
from app.services.kite_engine import order_journal, fill_ledger
from app.services.simulation.quotes import _parse_ts

_PENDING_REASON="broker_order_unresolved_after_bounded_reconciliation"


def _change(c,fn):
    return store.change(c.uid,c.account_id,c.signal_id,c.revision,fn)


def _intent(c,side,signal,qty,claim):
    row=order_journal.get(transport.intent_key(c,side=side,signal=signal))
    if row is not None:
        transport._verify(c,row,side=side,signal=signal,qty=qty,claim=claim)
    return row


async def _observe(c,client,intent,*,protective=False):
    _owned(c,client)
    history=await client.get_order_history(intent.order_id)
    if not isinstance(history,list) or not history or not isinstance(history[-1],dict):
        raise RuntimeError("broker order history unavailable")
    row=history[-1]
    for field,expected in (("order_id",intent.order_id),("tradingsymbol",c.symbol),
                           ("exchange",c.exchange),("product",c.product),
                           ("transaction_type",intent.side),
                           ("order_type","SL" if protective else "LIMIT")):
        if str(row.get(field,""))!=str(expected):
            raise RuntimeError("broker order identity conflict: "+field)
    if row.get("tag") is not None and row["tag"]!=intent.tag:
        raise RuntimeError("broker order tag differs from canonical intent")
    if type(row.get("quantity")) is not int or row["quantity"]!=intent.quantity:
        raise RuntimeError("broker requested quantity conflict")
    if _decimal(row.get("price"))!=_decimal(intent.payload.get("apex_limit")):
        raise RuntimeError("broker limit differs from owned request")
    if protective and _decimal(row.get("trigger_price"))!=_decimal(intent.payload.get("apex_trigger")):
        raise RuntimeError("broker stop differs from owned request")
    result=await _validated_snapshot(client,intent.order_id,intent.quantity,row)
    if not result.settled and result.reason!=_PENDING_REASON:
        raise RuntimeError("broker fill evidence unresolved: "+result.reason)
    _owned(c,client)
    observed=order_journal.observe_order(intent.intent_key,status=result.status,
        order_id=intent.order_id,filled_quantity=result.filled_quantity,
        average_price=result.average_price,raw=row)
    if observed.reconciliation_required:
        raise RuntimeError("canonical fill evidence conflict")
    current=observed.intent
    if current.filled_quantity!=result.filled_quantity:
        raise RuntimeError("broker cumulative observation regressed")
    expected_state={"COMPLETE":"FILLED","REJECTED":"REJECTED","CANCELLED":"CANCELLED"}.get(
        result.status,"PARTIAL" if result.filled_quantity else "SUBMITTED")
    if current.state!=expected_state:
        # An older TRIGGER PENDING observation must never resurrect a
        # terminal stop. The journal is authoritative when history regresses.
        raise RuntimeError("broker status differs from durable canonical state")
    if current.filled_quantity:
        parsed=_parse_ts(row.get("exchange_timestamp") or row.get("exchange_update_timestamp"))
        if parsed is None or not 0<parsed*1000<=time.time()*1000+5000:
            raise RuntimeError("broker fill exchange time unavailable or invalid")
        stamp=int(parsed*1000)
        applied=fill_ledger.record(account_id=c.account_id,uid=c.uid,symbol=c.symbol,
            exchange=c.exchange,side=current.side,order_id=current.order_id,
            cumulative_quantity=current.filled_quantity,cumulative_value=current.filled_value,
            source="entry" if current.side=="BUY" else "exit",lot_size=c.quantity,
            exchange_ts_ms=stamp,raw=row,reduce_only=current.side=="SELL")
        if applied.reconciliation_required or applied.reason not in {"accepted","duplicate"}:
            raise RuntimeError("signed fill ledger reconciliation required")
    return current,result.status


def _projected(intent):
    if intent.projection_pending:
        if not order_journal.mark_projected(intent.intent_key,intent.projection_version):
            # A newer broker observation may have won the CAS. Replay that
            # revision; do not overwrite or acknowledge newer evidence.
            raise RuntimeError("canonical projection version changed")


def _project(c,intent,transition):
    def apply(prior):
        updated=transition(prior)
        if intent.projection_pending:
            updated=flow.with_projection_receipt(prior,updated,intent_key=intent.intent_key,
                                                 projection_version=intent.projection_version)
        return updated
    c=_change(c,apply)
    _projected(intent)
    return c


def replay_projection_receipts(c):
    """ACK only an exact already-persisted journal version, never a newer fact."""
    for key,version in c.projection_receipts:
        intent=order_journal.get(key)
        if (intent is not None and intent.uid==c.uid and intent.account_id==c.account_id
                and intent.strategy_id==transport.STRATEGY_ID and intent.symbol==c.symbol
                and intent.generation_id==c.generation_id and not intent.reconciliation_required
                and intent.projection_pending and intent.projection_version==version):
            _projected(intent)
    return c


async def reconcile_entry(c,client):
    if not c.entry_claim or c.entry_settled:
        return c
    intent=_intent(c,"BUY",c.signal_id,c.quantity,c.entry_claim)
    if intent is None:
        if c.entry_order_id:
            raise RuntimeError("known entry lost canonical journal identity")
        return c  # absence cannot prove an earlier transport never sent
    if not intent.order_id:
        if intent.state=="REJECTED" and not intent.filled_quantity and not intent.reconciliation_required:
            return _change(c,lambda row:flow.refuse_unsent(row,claim=c.entry_claim))
        return c
    intent,_=await _observe(c,client,intent)
    if not c.entry_order_id:
        c=_change(c,lambda row:transport.entry_from_intent(row,intent))
    return _project(c,intent,lambda row:transport.entry_from_intent(row,intent))


async def reconcile_protection(c,client):
    claim=c.protection_claim or c.protection_order_claim
    if not claim or c.exit_claim or (not c.protection_claim and not c.protection_id):
        return c
    qty=c.protection_requested_qty if c.protection_claim else c.protection_qty
    signal=c.signal_id+":protect:"+claim
    intent=_intent(c,"SELL",signal,qty,claim)
    if intent is None or not intent.order_id:
        if c.protection_id:
            raise RuntimeError("known protective order lost canonical identity")
        return c
    if c.protection_id and c.protection_id!=intent.order_id:
        raise RuntimeError("owned protective order changed")
    intent,status=await _observe(c,client,intent,protective=True)
    if status=="TRIGGER PENDING" and intent.filled_quantity==0:
        if c.protection_claim:
            return _project(c,intent,lambda row:flow.protection_fact(row,claim=claim,
                protection_id=intent.order_id,quantity=qty,
                stop=_decimal(intent.payload["apex_trigger"])))
        return _project(c,intent,lambda row:row)
    if intent.state in {"CANCELLED","REJECTED"} and intent.filled_quantity==0:
        if c.protection_claim:
            return _project(c,intent,lambda row:flow.protection_cancelled_before_active(row,claim=claim))
        elif c.release_claim:
            return _project(c,intent,lambda row:flow.release_protection_fact(row,claim=c.release_claim,
                protection_id=intent.order_id))
        else:
            # An external cancellation is not an authorized cancellation claim.
            # Keep ownership fenced until explicitly reconciled.
            return _change(c,lambda row:flow.uncertain(row,"protective order cancelled outside owned release"))
    if status in {"OPEN","COMPLETE","CANCELLED"} or intent.filled_quantity:
        if c.protection_claim:
            c=_change(c,lambda row:flow.protection_fired_before_active(row,claim=claim,
                order_id=intent.order_id,quantity=qty,now_ms=int(time.time()*1000)))
        else:
            c=_change(c,lambda row:flow.triggered_exit_fact(row,
                protection_id=intent.order_id,child_order_id=intent.order_id,quantity=qty,now_ms=int(time.time()*1000)))
        return _project(c,intent,lambda row:transport.exit_from_intent(row,intent))
    # A previously verified stop that is no longer TRIGGER PENDING is not
    # fresh protection proof. Preserve ownership; refuse fresh exposure.
    if c.protection_id and c.state!="RECOVERY_REQUIRED":
        return _change(c,lambda row:flow.uncertain(row,"protective status no longer verified active"))
    return c


async def reconcile_exit(c,client):
    if not c.exit_claim:
        return c
    protective=c.exit_claim.startswith("trigger:")
    claim=c.protection_order_claim if protective else c.exit_claim
    signal=c.signal_id+(":protect:" if protective else ":exit:")+claim
    intent=_intent(c,"SELL",signal,c.exit_requested_qty,claim)
    if intent is None or not intent.order_id:
        if c.exit_order_id:
            raise RuntimeError("known exit lost canonical identity")
        return c
    intent,_=await _observe(c,client,intent,protective=protective)
    if not c.exit_order_id:
        c=_change(c,lambda row:transport.exit_from_intent(row,intent))
    return _project(c,intent,lambda row:transport.exit_from_intent(row,intent))
