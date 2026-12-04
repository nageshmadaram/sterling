from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest
from app.engines.apex import execution_lifecycle as flow
from app.engines.apex.execution_admission import EntryPlan
from app.services import apex_execution_coordinator as manager
from app.services import apex_execution_runtime as runtime
from app.services import apex_execution_transport as transport

UID="owner"
ACCOUNT="account"
SID="a"*64
POLICY=manager.ManagementPolicy(quote_age_ms=1000,exit_working_ms=1000,
                               max_exit_attempts=3,stop_limit_buffer_ticks=1,
                               max_protection_attempts=3)


def filled(qty=100,settled=True):
    p=EntryPlan(SID,"apex-c5:2026-12-04","TESTCE","NFO",100,
                D("21.55"),D("19.55"),D("22.70"),D("215"),D("2170"),2000)
    c=flow.new_campaign(p,uid=UID,account_id=ACCOUNT,tick=D(".05"),
                        cost_points=D(".15"),trail_distance=D("2"),exit_deadline_ms=20000)
    c=flow.claim_entry(c,claim="entry1",now_ms=1000)
    c=flow.acknowledge_entry(c,claim="entry1",order_id="buy1")
    return flow.entry_fact(c,order_id="buy1",cumulative_qty=qty,
                           cumulative_value=D("21.55")*qty,settled=settled)


def stop(c):
    c=flow.claim_protection(c,claim="protect1")
    return flow.protection_fact(c,claim="protect1",protection_id="SL1",quantity=c.remaining,stop=c.stop)


def quote(c,*,at=3000,bid="21.50",quantity=100):
    return manager.ManagementQuote(c.uid,c.account_id,c.exchange,c.symbol,c.product,
                                   at,at,quantity,D(bid))


def decide(c,q=None,*,at=3000,phase="continuous"):
    return manager.decide(c,q,now_ms=at,market_phase=phase,policy=POLICY)


def test_initial_stop_requires_current_owned_full_quantity_quote():
    c=filled()
    assert decide(c,quote(c)).action=="PROTECT"
    assert decide(c,quote(c)).price==D("19.50")
    assert decide(c,quote(c,at=1000)).action=="WAIT"
    assert decide(c,quote(c,quantity=99)).action=="WAIT"
    assert decide(c,replace(quote(c),account_id="foreign")).action=="WAIT"
    assert decide(c,quote(c),phase="closed").action=="WAIT"


def test_partial_fill_protected_and_known_remainder_cancelled():
    c=filled(50,False)
    assert decide(c,quote(c,quantity=50)).action=="PROTECT"
    c=flow.claim_protection(c,claim="pending")
    assert decide(c,quote(c)).action=="CANCEL_ENTRY"
    c=flow.claim_entry_cancel(c,claim="cancel")
    assert decide(c,quote(c)).action=="WAIT"


def test_sticky_exit_survives_rebound_and_requires_proven_release():
    c=stop(filled())
    c,reason=flow.observe_quote(c,bid="19.50",now_ms=3000,quote_ms=3000,max_age_ms=1000)
    assert reason=="STOP_CROSSED" and c.exit_reason==reason
    assert decide(c,quote(c,bid="22.00")).action=="RELEASE_STOP"
    c=flow.claim_protection_release(c,claim="cancel")
    assert decide(c,quote(c,bid="22.00")).action=="WAIT"
    c=flow.release_protection_fact(c,claim="cancel",protection_id="SL1")
    assert decide(c,quote(c,bid="22.00")).action=="EXIT"
    assert decide(c,quote(c,at=1000,bid="22.00")).action=="WAIT"


def test_trailing_preserves_stop_if_stale_or_at_attempt_limit():
    c=stop(filled())
    c,_=flow.observe_quote(c,bid="25.00",now_ms=3000,quote_ms=3000,max_age_ms=1000)
    assert c.stop==D("23.00") and c.protected_stop==D("19.55")
    assert decide(c,quote(c,bid="25.00")).action=="RELEASE_STOP"
    assert decide(c,quote(c,at=1000,bid="25.00")).action=="WAIT"
    c=replace(c,protection_attempts=3)
    assert decide(c,quote(c,bid="25.00")).action=="WAIT"


def test_exit_reprice_requires_known_working_order_and_confirmed_cancellation():
    c=flow.request_exit(filled(),reason="SESSION_EXIT")
    c=flow.claim_exit(c,claim="exit1",now_ms=1000)
    assert decide(c,quote(c)).action=="WAIT"
    c=flow.acknowledge_exit(c,claim="exit1",order_id="SELL1")
    assert decide(c,quote(c)).action=="CANCEL_EXIT"
    c=flow.claim_exit_cancel(c,claim="cancel")
    assert decide(c,quote(c)).action=="WAIT"
    c=flow.exit_fact(c,order_id="SELL1",cumulative_qty=40,cumulative_value=D("840"),settled=True)
    assert c.remaining==60 and c.exit_cancel_claim==""
    assert decide(c,quote(c)).action=="EXIT"
    assert decide(replace(c,exit_attempts=3),quote(c)).action=="WAIT"


def test_exact_canonical_reduction_claim(monkeypatch):
    c=flow.claim_protection(filled(),claim="protect1")
    request=transport.protection_request(c,limit_price="19.50")
    monkeypatch.setattr(runtime.store,"load",lambda uid,account,sid:c)
    assert runtime.canonical_reduction_refusal(request) is None
    assert runtime.canonical_reduction_refusal(replace(request,quantity=101))
    assert runtime.canonical_reduction_refusal(replace(request,side="BUY"))
    assert runtime.canonical_reduction_refusal(replace(request,trigger_price=19.60))
    assert runtime.canonical_reduction_refusal(replace(request,payload={**request.payload,"apex_claim":"foreign"}))


@pytest.mark.asyncio
async def test_cycle_reconciles_before_one_effect(monkeypatch):
    c=filled()
    calls=[]
    monkeypatch.setattr(manager.store,"load",lambda *args:c)
    def change(uid,account,sid,revision,fn):
        nonlocal c
        assert revision==c.revision
        c=fn(c)
        return c
    monkeypatch.setattr(manager.store,"change",change)
    monkeypatch.setattr(manager.recovery,"replay_projection_receipts",lambda row:calls.append("replay"))
    def rec(name):
        async def run(row,client):
            calls.append(name)
            return row
        return run
    for name in ("reconcile_entry","reconcile_protection","reconcile_exit"):
        monkeypatch.setattr(manager.recovery,name,rec(name))
    async def provider(row):
        calls.append("quote")
        return quote(row)
    async def protection(row,client,*,limit_price):
        calls.append("protect")
        assert limit_price==D("19.50")
        return row
    monkeypatch.setattr(manager.runtime,"submit_protection",protection)
    _,decision=await manager.cycle(c,NS(),quote_provider=provider,clock=lambda:3000,
                                   market_phase_provider=lambda:"continuous",policy=POLICY)
    assert decision.action=="PROTECT"
    assert calls==["replay","reconcile_entry","reconcile_protection","reconcile_exit","quote","protect"]
