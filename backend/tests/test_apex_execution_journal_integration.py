"""Real temporary SQLite journal + ledger + campaign store; fake broker only."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from types import SimpleNamespace as NS
import time

import pytest
from app.engines.apex.execution_admission import EntryPlan
from app.engines.apex import execution_lifecycle as flow
from app.services import db, apex_execution_store as store
from app.services import apex_execution_runtime as runtime
from app.services import apex_execution_reconciliation as recovery
from app.services import apex_execution_transport as transport
from app.services.execution_service import ExecutionResult
from app.services.kite_engine import order_journal, fill_ledger

UID="apex-journal-integration"
ACCOUNT="apex-test-broker"
SYMBOL="TESTCE"
SID="b"*64


@pytest.fixture
def env(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"journal.db"))
    monkeypatch.setattr(db,"_available",True)
    assert db.init()
    # This is a fake transport fixture; no authority changes in application code.
    monkeypatch.setattr(runtime,"_scope",lambda c:None)
    monkeypatch.setattr(runtime,"_owned",lambda c,client:None)
    monkeypatch.setattr(recovery,"_owned",lambda c,client:None)
    async def capital(client):return 100000
    monkeypatch.setattr(runtime,"available_entry_capital",capital)
    class Broker:
        def __init__(self):
            self.orders={}
            self.intents={}
            self.sends=[]
            self.clock=datetime.now(timezone.utc)
        async def get_order_history(self,oid):
            return [dict(self.orders[oid])]
        def fact(self,oid,status,qty,average):
            self.clock+=timedelta(seconds=1)
            self.orders[oid].update(status=status,filled_quantity=qty,
                average_price=average,exchange_timestamp=self.clock.isoformat())
    broker=Broker()
    async def send(request,*,broker_client,risk_approval=None):
        assert broker_client is broker
        intent=order_journal.reserve(uid=request.uid,account_id=request.account_id,
            strategy_id=request.strategy_id,generation_id=request.generation_id,
            signal_id=request.signal_id,exchange=request.exchange,symbol=request.symbol,
            side=request.side,quantity=request.quantity,payload=request.payload)
        assert order_journal.claim_submission(intent.intent_key)
        oid="O"+str(len(broker.sends)+1)
        broker.sends.append((request.side,request.order_type,request.quantity))
        broker.intents[oid]=intent.intent_key
        broker.orders[oid]=dict(order_id=oid,tradingsymbol=request.symbol,
            exchange=request.exchange,product=request.payload["product"],
            transaction_type=request.side,order_type=request.order_type,
            quantity=request.quantity,price=request.price,trigger_price=request.trigger_price,
            tag=intent.tag,status="OPEN",filled_quantity=0,average_price=0,
            exchange_timestamp=broker.clock.isoformat())
        order_journal.acknowledge(intent.intent_key,oid)
        return ExecutionResult(True,"ACKNOWLEDGED",order_id=oid,intent_key=intent.intent_key)
    async def cancel(uid,account_id,oid,*,broker_client):
        assert (uid,account_id,broker_client)==(UID,ACCOUNT,broker)
        # Deliberately leave the history unchanged until the test proves cancellation.
        return ExecutionResult(True,"ACKNOWLEDGED",order_id=oid)
    monkeypatch.setattr(runtime.execution_service,"submit_order",send)
    monkeypatch.setattr(runtime.execution_service,"cancel_order",cancel)
    return broker


def prepared():
    now=int(time.time()*1000)
    plan=EntryPlan(SID,"g",SYMBOL,"NFO",100,D("21"),D("19"),D("22.15"),
                   D("215"),D("2115"),now+30000)
    return store.create(flow.new_campaign(plan,uid=UID,account_id=ACCOUNT,
                       tick=D(".05"),cost_points=D(".15"),trail_distance=D("2"),
                       exit_deadline_ms=now+120000))


async def entered(broker):
    c=await runtime.submit_entry(prepared(),broker,revalidate=lambda row:True)
    assert c.entry_order_id=="O1" and c.remaining==0
    broker.fact("O1","COMPLETE",100,21)
    c=await recovery.reconcile_entry(c,broker)
    assert c.entry_settled and c.remaining==100
    return c


async def armed(broker):
    c=await entered(broker)
    c=await runtime.submit_protection(c,broker,limit_price="18.95")
    assert c.protection_claim and not c.protected
    broker.fact("O2","TRIGGER PENDING",0,0)
    c=await recovery.reconcile_protection(c,broker)
    assert c.protected and c.protection_id=="O2"
    return c


@pytest.mark.asyncio
async def test_durable_entry_stop_trigger_and_exit_without_duplicate_send(env):
    c=await armed(env)
    assert fill_ledger.inventory(ACCOUNT,UID,SYMBOL).net_quantity==100
    assert not order_journal.get(env.intents["O1"]).projection_pending
    assert not order_journal.get(env.intents["O2"]).projection_pending
    # The regular SL order itself becomes the exit, never a second SELL.
    env.fact("O2","COMPLETE",100,19)
    c=await recovery.reconcile_protection(c,env)
    assert c.state=="CLOSED" and c.remaining==0 and c.sell_value==D("1900")
    assert fill_ledger.inventory(ACCOUNT,UID,SYMBOL).net_quantity==0
    c=store.load(UID,ACCOUNT,SID)
    recovery.replay_projection_receipts(c)
    assert env.sends==[("BUY","LIMIT",100),("SELL","SL",100)]


@pytest.mark.asyncio
async def test_stop_cancel_ack_does_not_allow_exit_until_broker_terminal(env):
    c=await armed(env)
    c=store.change(UID,ACCOUNT,SID,c.revision,lambda row:flow.request_exit(row,reason="SESSION_EXIT"))
    c=await runtime.cancel_protection(c,env)
    with pytest.raises(ValueError):
        await runtime.submit_exit(c,env,limit_price="20")
    c=await recovery.reconcile_protection(c,env)
    assert c.protection_id=="O2" and c.release_claim
    env.fact("O2","CANCELLED",0,0)
    c=await recovery.reconcile_protection(c,env)
    assert not c.protection_id and not c.release_claim
    c=await runtime.submit_exit(c,env,limit_price="20")
    assert c.exit_order_id=="O3" and c.remaining==100
    env.fact("O3","COMPLETE",100,20)
    c=await recovery.reconcile_exit(c,env)
    assert c.state=="CLOSED" and fill_ledger.inventory(ACCOUNT,UID,SYMBOL).net_quantity==0
    assert len(env.sends)==3


@pytest.mark.asyncio
async def test_stale_history_cannot_resurrect_terminal_protection(env):
    c=await entered(env)
    c=await runtime.submit_protection(c,env,limit_price="18.95")
    order_journal.observe_order(env.intents["O2"],status="CANCELLED",
                                order_id="O2",filled_quantity=0,average_price=0)
    env.fact("O2","TRIGGER PENDING",0,0)
    with pytest.raises(RuntimeError,match="durable canonical state"):
        await recovery.reconcile_protection(c,env)
    assert not store.load(UID,ACCOUNT,SID).protected
    assert len(env.sends)==2


@pytest.mark.asyncio
async def test_projection_ack_crash_replays_without_another_buy(env,monkeypatch):
    c=await runtime.submit_entry(prepared(),env,revalidate=lambda row:True)
    env.fact("O1","COMPLETE",100,21)
    original=order_journal.mark_projected
    monkeypatch.setattr(order_journal,"mark_projected",lambda *args:False)
    with pytest.raises(RuntimeError,match="projection version changed"):
        await recovery.reconcile_entry(c,env)
    c=store.load(UID,ACCOUNT,SID)
    assert c.remaining==100 and c.entry_settled and c.projection_receipts
    assert fill_ledger.inventory(ACCOUNT,UID,SYMBOL).net_quantity==100
    monkeypatch.setattr(order_journal,"mark_projected",original)
    recovery.replay_projection_receipts(c)
    assert not order_journal.get(env.intents["O1"]).projection_pending
    assert fill_ledger.inventory(ACCOUNT,UID,SYMBOL).net_quantity==100
    assert len(env.sends)==1
