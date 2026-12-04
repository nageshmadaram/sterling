from datetime import datetime,timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
import pytest

from app.engines.apex.execution_admission import EntryPlan
from app.engines.apex import execution_lifecycle as flow
from app.services import apex_execution_worker as worker
from app.services.apex_execution_coordinator import ManagementPolicy

NOW=1796358600000
POLICY=ManagementPolicy(1000,1000,3,1,3)

def filled():
    p=EntryPlan("a"*64,"g","TESTCE","NFO",100,D("21.55"),D("19.55"),
                D("22.70"),D("215"),D("2170"),NOW+1000)
    c=flow.new_campaign(p,uid="owner",account_id="account",tick=D(".05"),
                        cost_points=D(".15"),trail_distance=D("2"),exit_deadline_ms=NOW+60000)
    c=flow.claim_entry(c,claim="claim",now_ms=NOW)
    c=flow.acknowledge_entry(c,claim="claim",order_id="BUY1")
    return flow.entry_fact(c,order_id="BUY1",cumulative_qty=100,cumulative_value=D("2155"),settled=True)

def payload():
    return {"timestamp":datetime.fromtimestamp(NOW/1000,timezone.utc).isoformat(),
            "last_price":21.50,"depth":{"buy":[{"price":21.50,"quantity":40},
                                             {"price":21.45,"quantity":60}],
                                      "sell":[{"price":21.55,"quantity":100}]}}

def test_full_quantity_quote_and_clock():
    c=filled()
    q=worker.quote_from_payload(c,payload(),received_ms=NOW,now_ms=NOW,policy=POLICY)
    assert q.bid==D("21.45") and q.executable_quantity==100 and q.account_id=="account"
    assert worker.quote_from_payload(c,payload(),received_ms=NOW-1001,now_ms=NOW,policy=POLICY) is None
    row=payload()
    row["last_trade_time"]=row.pop("timestamp")
    assert worker.quote_from_payload(c,row,received_ms=NOW,now_ms=NOW,policy=POLICY) is None
    row=payload()
    row["depth"]["buy"][1]["quantity"]=59
    assert worker.quote_from_payload(c,row,received_ms=NOW,now_ms=NOW,policy=POLICY) is None

def test_management_off_by_default(monkeypatch):
    monkeypatch.delenv("STERLING_APEX_MANAGEMENT",raising=False)
    assert worker.configured_management() is None

@pytest.mark.asyncio
async def test_reconcile_existing_only_when_management_disabled(monkeypatch):
    c=filled()
    calls=[]
    account=NS(id=c.account_id,is_paper=False,connected=True,token_is_live=True)
    monkeypatch.setattr(worker,"configured_management",lambda:None)
    monkeypatch.setattr(worker.store,"all_campaigns",lambda:[c])
    monkeypatch.setattr(worker.recovery,"replay_projection_receipts",lambda row:calls.append("receipt"))
    monkeypatch.setattr(worker.accounts,"get",lambda *args:account)
    monkeypatch.setattr(worker.accounts,"get_active",lambda *args:account)
    monkeypatch.setattr(worker.accounts,"is_sim_account",lambda *args:False)
    async def client(a):return NS()
    monkeypatch.setattr(worker.accounts,"acquire_client",client)
    async def reconcile(row,client):calls.append("reconcile");return row
    monkeypatch.setattr(worker,"reconcile_only",reconcile)
    async def forbidden(*a,**k):raise AssertionError("management write")
    monkeypatch.setattr(worker.manager,"cycle",forbidden)
    await worker.supervise_once()
    assert calls==["receipt","reconcile"]
    account.token_is_live=False
    await worker.supervise_once()
    assert calls==["receipt","reconcile","receipt"]

@pytest.mark.asyncio
async def test_explicit_management_routes_existing_campaign_to_coordinator(monkeypatch):
    c=filled()
    calls=[]
    account=NS(id=c.account_id,is_paper=False,connected=True,token_is_live=True)
    monkeypatch.setattr(worker,"configured_management",lambda:POLICY)
    monkeypatch.setattr(worker.store,"all_campaigns",lambda:[c])
    monkeypatch.setattr(worker.recovery,"replay_projection_receipts",lambda row:None)
    monkeypatch.setattr(worker.accounts,"get",lambda *args:account)
    monkeypatch.setattr(worker.accounts,"get_active",lambda *args:account)
    monkeypatch.setattr(worker.accounts,"is_sim_account",lambda *args:False)
    async def client(a):return NS()
    monkeypatch.setattr(worker.accounts,"acquire_client",client)
    async def cycle(row,client,**kwargs):
        assert kwargs["policy"]==POLICY and row==c
        calls.append(row.signal_id)
    monkeypatch.setattr(worker.manager,"cycle",cycle)
    await worker.supervise_once()
    assert calls==[c.signal_id]
