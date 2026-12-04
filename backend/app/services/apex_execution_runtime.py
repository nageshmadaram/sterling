"""APEX draft execution dispatcher, not wired into any production worker.

All writes go through Sterling's canonical authority; no direct Kite order
calls, global switch mutations, release-scope changes or retry of a prior
claim. Callers must use trusted server-owned account and quote state.
"""
import time
from uuid import uuid4

from app.core.release_scope import may_originate
from app.engines.apex import execution_lifecycle as flow
from app.services import apex_execution_store as store
from app.services import apex_execution_transport as transport
from app.services.canonical_strategy_entry import available_entry_capital
from app.services.execution_service import execution_service
from app.services.exchanges.kite import accounts


def _now():
    return int(time.time()*1000)


def _change(c, fn):
    return store.change(c.uid,c.account_id,c.signal_id,c.revision,fn)


def _owned(c,client):
    account=accounts.get(c.uid,c.account_id)
    active=accounts.get_active(c.uid)
    if (account is None or active is None or str(active.id)!=c.account_id
            or account.is_paper or getattr(client,"_is_paper",None) is not False
            or str(getattr(client,"_account_id",""))!=c.account_id
            or not accounts.client_is_current(client,user_id=c.uid)):
        raise PermissionError("current owned broker session required")


def _scope(c):
    # Intentionally not granted by this draft. APEX cannot become a real
    # originator merely because the global switch is enabled.
    if not may_originate(transport.STRATEGY_ID,c.uid):
        raise PermissionError("APEX execution is outside the authorized release scope")


def _quarantine(c,reason):
    return _change(c,lambda prior:flow.uncertain(prior,reason))


async def _send(c,request,client,approval=None):
    """Only used immediately after the successful durable claim in this call."""
    try:
        result=await execution_service.submit_order(request,broker_client=client,risk_approval=approval)
    except Exception:
        return _quarantine(c,"canonical submission outcome unconfirmed"),None
    if not result.order_id:
        # Even an error status can follow a wire send. Do not retry or
        # convert a missing order identifier into a definitive rejection.
        return _quarantine(c,"canonical order identity unavailable; reconcile existing claim"),result
    return c,result


async def submit_entry(c,client,*,revalidate):
    """Claim once, send through canonical admission, persist ACK as identity only.

    revalidate is an internal callback comparing the trusted current signal,
    book, ownership and limits to the prepared plan; not a public input.
    Canonical final-send admission must also verify the owned claim.
    """
    _scope(c)
    _owned(c,client)
    available=await available_entry_capital(client)
    _owned(c,client)
    if revalidate(c) is not True:
        raise PermissionError("APEX plan changed before claim")
    now=_now()
    claimed=_change(c,lambda prior:flow.claim_entry(prior,claim=uuid4().hex,now_ms=now))
    try:
        request,approval=transport.entry_request(claimed,available_capital=available,now_ms=_now())
    except (ValueError,TypeError,ArithmeticError):
        # No canonical submission call occurred.
        return _change(claimed,lambda prior:flow.refuse_unsent(prior,claim=claimed.entry_claim))
    updated,result=await _send(claimed,request,client,approval)
    if result is None or not result.order_id:
        return updated
    return _change(updated,lambda prior:flow.acknowledge_entry(
        prior,claim=updated.entry_claim,order_id=str(result.order_id)))


async def submit_protection(c,client,*,limit_price):
    """Claim a regular SL-L order, keep it unconfirmed until broker evidence."""
    _owned(c,client)
    claimed=_change(c,lambda prior:flow.claim_protection(prior,claim=uuid4().hex))
    try:
        request=transport.protection_request(claimed,limit_price=limit_price)
    except (ValueError,TypeError,ArithmeticError):
        return _quarantine(claimed,"invalid stop-limit request; owned claim requires review")
    updated,result=await _send(claimed,request,client)
    # The canonical journal owns the ACK; an active stop requires independent
    # order-history verification and exact campaign projection.
    return updated


async def cancel_entry(c,client):
    """Cancel a confirmed working entry remainder once; fill settlement is separate."""
    _owned(c,client)
    claimed=_change(c,lambda prior:flow.claim_entry_cancel(prior,claim=uuid4().hex))
    try:
        result=await execution_service.cancel_order(claimed.uid,claimed.account_id,
            claimed.entry_order_id,broker_client=client)
    except Exception:
        return _quarantine(claimed,"entry remainder cancellation uncertain")
    if not result.success:
        return _quarantine(claimed,"entry remainder cancellation requires reconciliation")
    return claimed


async def cancel_protection(c,client):
    """Fence a cancellation before transport; never equate ACK with release."""
    _owned(c,client)
    claimed=_change(c,lambda prior:flow.claim_protection_release(prior,claim=uuid4().hex))
    try:
        result=await execution_service.cancel_order(claimed.uid,claimed.account_id,
            claimed.protection_id,broker_client=client)
    except Exception:
        return _quarantine(claimed,"protection cancellation outcome uncertain")
    if not result.success:
        return _quarantine(claimed,"protection cancellation requires reconciliation")
    return claimed


async def submit_exit(c,client,*,limit_price):
    """A new owned exit only after terminal entry and proven stop release."""
    _owned(c,client)
    claimed=_change(c,lambda prior:flow.claim_exit(prior,claim=uuid4().hex,now_ms=_now()))
    try:
        request=transport.exit_request(claimed,limit_price=limit_price)
    except (ValueError,TypeError,ArithmeticError):
        return _quarantine(claimed,"invalid priced exit; claim requires review")
    updated,result=await _send(claimed,request,client)
    if result is None or not result.order_id:
        return updated
    return _change(updated,lambda prior:flow.acknowledge_exit(
        prior,claim=updated.exit_claim,order_id=str(result.order_id)))


async def cancel_exit(c,client):
    """Cancel the exact working owned exit once; never assume it has stopped."""
    _owned(c,client)
    claimed=_change(c,lambda prior:flow.claim_exit_cancel(prior,claim=uuid4().hex))
    try:
        result=await execution_service.cancel_order(claimed.uid,claimed.account_id,
            claimed.exit_order_id,broker_client=client)
    except Exception:
        return _quarantine(claimed,"exit cancellation outcome uncertain")
    if not result.success:
        return _quarantine(claimed,"exit cancellation requires reconciliation")
    return claimed


def canonical_entry_refusal(request,*,now_ms=None):
    """Final-send owned claim fence for the canonical execution authority."""
    try:
        payload=request.payload or {}
        c=store.load(request.uid,request.account_id,request.signal_id)
        if c is None or c.state!="ENTRY_CLAIMED" or c.entry_order_id:
            return "APEX has no current submitting claim"
        now=_now() if now_ms is None else now_ms
        expected,_=transport.entry_request(c,available_capital=request.available_capital,now_ms=now)
        if (request.strategy_id!=expected.strategy_id or request.generation_id!=expected.generation_id
                or request.exchange!=expected.exchange or request.symbol!=expected.symbol
                or request.side!=expected.side or request.quantity!=expected.quantity
                or request.order_type!=expected.order_type or request.price!=expected.price
                or request.capital_required!=expected.capital_required
                or payload.get("product")!=c.product or payload.get("apex_claim")!=c.entry_claim
                or payload.get("apex_entry_deadline_ms")!=c.entry_deadline_ms):
            return "APEX owned claim differs from canonical request"
    except Exception:
        return "APEX owned entry claim is stale or unreadable"
    return None


def canonical_reduction_refusal(request):
    """Only a durable exclusive APEX SELL claim may reach canonical transport."""
    try:
        payload=request.payload or {}
        signal=request.signal_id
        if not isinstance(signal,str) or len(signal)<=64:
            return "APEX reduction has no campaign identity"
        c=store.load(request.uid,request.account_id,signal[:64])
        if c is None:
            return "APEX reduction has no owned campaign"
        kind=payload.get("intent_type")
        if kind=="APEX_PROTECTION":
            expected=transport.protection_request(c,limit_price=payload["apex_limit"])
        elif kind=="EXIT":
            expected=transport.exit_request(c,limit_price=payload["apex_limit"])
        else:
            return "APEX reduction claim type invalid"
        if any(getattr(request,name)!=getattr(expected,name) for name in (
                "strategy_id","generation_id","signal_id","exchange","symbol","side",
                "quantity","order_type","price","trigger_price","exposure_effect")):
            return "APEX reduction differs from owned claim"
        for key,value in expected.payload.items():
            if payload.get(key)!=value:
                return "APEX reduction payload differs from owned claim"
    except Exception:
        return "APEX owned reduction claim is unreadable or changed"
    return None
