from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace as NS
import sqlite3

import pytest
from app.engines.apex.execution_admission import EntryPlan
from app.engines.apex import execution_lifecycle as flow
from app.services import apex_execution_store as store
from app.services import apex_execution_transport as transport
from app.services.execution_service import ExposureEffect

SID="a"*64
UID="apex-lifecycle-test"
ACCOUNT="owned-account"
NOW=1000


def new():
    p=EntryPlan(SID,"apex-c5:2026-12-04","TEST26DEC100CE","NFO",100,
                D("21.55"),D("19.55"),D("22.70"),D("215"),D("2170"),2000)
    return flow.new_campaign(p,uid=UID,account_id=ACCOUNT,tick=D(".05"),
                             cost_points=D(".15"),trail_distance=D("2"),
                             exit_deadline_ms=20000)


def filled(qty=100,settled=True):
    c=flow.claim_entry(new(),claim="entry1",now_ms=NOW)
    c=flow.acknowledge_entry(c,claim="entry1",order_id="buy1")
    return flow.entry_fact(c,order_id="buy1",cumulative_qty=qty,
                           cumulative_value=D("21.55")*qty,settled=settled)


def protected(c):
    c=flow.claim_protection(c,claim="stop1")
    return flow.protection_fact(c,claim="stop1",protection_id="sell-stop1",
                                quantity=c.remaining,stop=c.stop)


def released(c):
    c=flow.claim_protection_release(c,claim="cancel1")
    return flow.release_protection_fact(c,claim="cancel1",protection_id="sell-stop1")


def test_ack_is_not_fill_and_entry_claim_cannot_be_replayed():
    c=flow.claim_entry(new(),claim="entry1",now_ms=NOW)
    assert c.remaining==0
    with pytest.raises(ValueError):
        flow.claim_entry(c,claim="entry2",now_ms=NOW)
    c=flow.acknowledge_entry(c,claim="entry1",order_id="buy1")
    assert c.state=="ENTRY_WORKING" and c.remaining==0 and not c.protected


def test_unclaimed_expired_plan_can_be_retired_but_unknown_cannot():
    c=flow.expire_unsent(new(),now_ms=2000)
    assert c.state=="NO_FILL"
    c=flow.claim_entry(new(),claim="entry1",now_ms=NOW)
    c=flow.uncertain(c,"lost broker response")
    with pytest.raises(ValueError):
        flow.expire_unsent(c,now_ms=3000)
    with pytest.raises(ValueError):
        flow.claim_entry(c,claim="entry2",now_ms=NOW)


def test_partial_fill_and_exact_protection_without_assuming_remainder_settled():
    c=filled(50,False)
    c=protected(c)
    assert c.remaining==50 and c.protection_qty==50 and not c.entry_settled
    with pytest.raises(ValueError):
        flow.claim_exit(c,claim="exit1")
    with pytest.raises(ValueError):
        flow.claim_protection_release(c,claim="cancel1")
    c=flow.entry_fact(c,order_id="buy1",cumulative_qty=100,
                      cumulative_value=D("2155"),settled=True)
    assert c.remaining==100 and not c.protected
    with pytest.raises(ValueError):
        flow.claim_protection(c,claim="duplicate")
    c=released(c)
    c=protected(c)
    assert c.protected and c.protection_qty==100


def test_cumulative_replay_and_regression():
    c=filled()
    assert flow.entry_fact(c,order_id="buy1",cumulative_qty=100,
                           cumulative_value=D("2155"),settled=True)==c
    with pytest.raises(ValueError):
        flow.entry_fact(c,order_id="buy1",cumulative_qty=99,
                        cumulative_value=D("2133.45"),settled=True)
    with pytest.raises(ValueError):
        flow.entry_fact(c,order_id="other",cumulative_qty=100,
                        cumulative_value=D("2155"),settled=True)


def test_no_sell_while_protection_or_cancellation_claim_exists():
    c=protected(filled())
    with pytest.raises(ValueError):
        flow.claim_exit(c,claim="exit1")
    c=flow.claim_protection_release(c,claim="cancel1")
    with pytest.raises(ValueError):
        flow.claim_exit(c,claim="exit1")
    with pytest.raises(ValueError):
        flow.release_protection_fact(c,claim="wrong",protection_id="sell-stop1")
    c=flow.release_protection_fact(c,claim="cancel1",protection_id="sell-stop1")
    c=flow.claim_exit(c,claim="exit1")
    assert c.exit_requested_qty==100


def test_partial_sell_residual_and_no_double_sell():
    c=flow.claim_exit(filled(),claim="exit1")
    c=flow.acknowledge_exit(c,claim="exit1",order_id="sell1")
    c=flow.exit_fact(c,order_id="sell1",cumulative_qty=40,cumulative_value=D("920"),settled=False)
    assert c.remaining==60
    with pytest.raises(ValueError):
        flow.claim_exit(c,claim="duplicate")
    c=flow.exit_fact(c,order_id="sell1",cumulative_qty=40,cumulative_value=D("920"),settled=True)
    assert c.state=="MANAGING" and c.remaining==60
    c=flow.claim_exit(c,claim="exit2")
    c=flow.acknowledge_exit(c,claim="exit2",order_id="sell2")
    c=flow.exit_fact(c,order_id="sell2",cumulative_qty=60,cumulative_value=D("1380"),settled=True)
    assert c.state=="CLOSED" and c.remaining==0 and c.sell_value==D("2300")


def test_regular_stop_is_the_exit_child_not_a_second_sell():
    c=protected(filled())
    with pytest.raises(ValueError):
        flow.triggered_exit_fact(c,protection_id="sell-stop1",child_order_id="foreign",quantity=100)
    c=flow.triggered_exit_fact(c,protection_id="sell-stop1",child_order_id="sell-stop1",quantity=100)
    assert c.state=="EXIT_WORKING" and c.exit_order_id=="sell-stop1"
    with pytest.raises(ValueError):
        flow.claim_exit(c,claim="duplicate")
    c=flow.exit_fact(c,order_id="sell-stop1",cumulative_qty=100,cumulative_value=D("1900"),settled=True)
    assert c.state=="CLOSED"


def test_profit_trail_monotone_and_exit_is_not_a_fill():
    c=protected(filled())
    c,reason=flow.observe_quote(c,bid="25.00",now_ms=3000,quote_ms=3000,max_age_ms=1000)
    assert reason is None and c.stop==D("23.00") and not c.protected
    c,reason=flow.observe_quote(c,bid="24.00",now_ms=3100,quote_ms=3100,max_age_ms=1000)
    assert reason is None and c.stop==D("23.00")
    c,reason=flow.observe_quote(c,bid="22.90",now_ms=3200,quote_ms=3200,max_age_ms=1000)
    assert reason=="STOP_CROSSED" and c.remaining==100
    assert flow.session_exit_due(c,now_ms=20000)


def test_canonical_buy_and_stop_limit_and_exit_requests():
    c=flow.claim_entry(new(),claim="entry1",now_ms=NOW)
    request,approval=transport.entry_request(c,available_capital="5000",now_ms=NOW)
    assert request.strategy_id=="apex" and request.signal_id==SID
    assert request.order_type=="LIMIT" and request.quantity==100 and request.price==21.55
    assert request.payload["product"]=="MIS" and approval.capital_required==2155
    with pytest.raises(ValueError):
        transport.entry_request(c,available_capital="2000",now_ms=NOW)
    c=flow.claim_protection(filled(),claim="protect1")
    request=transport.protection_request(c,limit_price="19.50")
    assert request.order_type=="SL" and request.side=="SELL" and request.trigger_price==19.55
    assert request.exposure_effect==ExposureEffect.REDUCE_EXPOSURE and request.price==19.5
    with pytest.raises(ValueError):
        transport.protection_request(c,limit_price="19.60")
    c=flow.claim_exit(filled(),claim="exit1")
    request=transport.exit_request(c,limit_price="21.00")
    assert request.order_type=="LIMIT" and request.side=="SELL"
    assert request.exposure_effect==ExposureEffect.REDUCE_EXPOSURE and request.quantity==100


def intent(c,*,side="BUY",signal=SID,claim="entry1",oid="buy1",qty=100,filled=0,value=0,state="SUBMITTED"):
    return NS(uid=c.uid,account_id=c.account_id,strategy_id="apex",
              generation_id=c.generation_id,signal_id=signal,exchange=c.exchange,symbol=c.symbol,
              side=side,quantity=qty,intent_key=transport.intent_key(c,side=side,signal=signal),
              payload={"product":"MIS","apex_claim":claim},reconciliation_required=False,
              order_id=oid,filled_quantity=filled,filled_value=value,state=state)


def test_restart_replays_exact_journal_without_sending():
    c=flow.claim_entry(new(),claim="entry1",now_ms=NOW)
    i=intent(c,filled=100,value=2155,state="FILLED")
    c=transport.entry_from_intent(c,i)
    assert c.entry_order_id=="buy1" and c.remaining==0
    c=transport.entry_from_intent(c,i)
    assert c.remaining==100 and c.entry_settled
    assert transport.entry_from_intent(c,i)==c
    i.account_id="foreign"
    with pytest.raises(ValueError):
        transport.entry_from_intent(c,i)


@pytest.fixture
def local_db(tmp_path,monkeypatch):
    # Real SQLite CAS/transactions; isolated from the application's production DB.
    path=tmp_path/"campaign.db"
    @contextmanager
    def connection():
        conn=sqlite3.connect(path)
        conn.row_factory=sqlite3.Row
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()
    with connection() as conn:
        conn.execute("CREATE TABLE system_config(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    def get_config(k):
        with connection() as conn:
            row=conn.execute("SELECT value FROM system_config WHERE key=?",(k,)).fetchone()
            return row[0] if row else ""
    monkeypatch.setattr(store.db,"connection",connection)
    monkeypatch.setattr(store.db,"is_available",lambda:True)
    monkeypatch.setattr(store.db,"get_config_strict",get_config)


def test_store_exact_owner_and_durable_claim_cas(local_db):
    c=store.create(new())
    assert store.create(new())==c
    c=store.change(UID,ACCOUNT,SID,0,lambda row:flow.claim_entry(row,claim="entry1",now_ms=NOW))
    assert store.load(UID,ACCOUNT,SID)==c
    assert store.load("other",ACCOUNT,SID) is None
    assert store.list_owned(UID,ACCOUNT)==[c]
    with pytest.raises(ValueError):
        store.change(UID,ACCOUNT,SID,0,lambda row:row)
    with pytest.raises(RuntimeError):
        store.create(replace(new(),signal_id="b"*64))
    with pytest.raises(ValueError):
        store.change(UID,ACCOUNT,SID,c.revision,lambda row:replace(row,revision=row.revision+1,symbol="FOREIGN"))
    assert store.load(UID,ACCOUNT,SID)==c


def test_durable_projection_receipt_replays_exact_version_only(local_db,monkeypatch):
    from app.services import apex_execution_reconciliation as recovery
    c=store.create(new())
    c=store.change(UID,ACCOUNT,SID,0,lambda row:flow.claim_entry(row,claim="entry1",now_ms=NOW))
    c=store.change(UID,ACCOUNT,SID,c.revision,lambda row:flow.acknowledge_entry(row,claim="entry1",order_id="buy1"))
    i=intent(c,filled=100,value=2155,state="FILLED")
    i.projection_pending=True
    i.projection_version=7
    c=store.change(UID,ACCOUNT,SID,c.revision,lambda row:flow.with_projection_receipt(
        row,transport.entry_from_intent(row,i),intent_key=i.intent_key,projection_version=7))
    assert store.load(UID,ACCOUNT,SID).projection_receipts==((i.intent_key,7),)
    acks=[]
    monkeypatch.setattr(recovery.order_journal,"get",lambda key:i)
    monkeypatch.setattr(recovery.order_journal,"mark_projected",lambda key,version:acks.append((key,version)) or True)
    recovery.replay_projection_receipts(store.load(UID,ACCOUNT,SID))
    assert acks==[(i.intent_key,7)]
    i.projection_version=8
    recovery.replay_projection_receipts(store.load(UID,ACCOUNT,SID))
    assert len(acks)==1


@pytest.mark.asyncio
async def test_production_scope_cannot_be_bypassed(local_db,monkeypatch):
    from app.services import apex_execution_runtime as runtime
    c=store.create(new())
    calls=[]
    async def send(*a,**k):
        calls.append(1)
        raise AssertionError("unexpected canonical send")
    monkeypatch.setattr(runtime.execution_service,"submit_order",send)
    with pytest.raises(PermissionError,match="outside the authorized release scope"):
        await runtime.submit_entry(c,NS(),revalidate=lambda row:True)
    assert calls==[] and store.load(UID,ACCOUNT,SID)==c


def test_central_ownership_blocks_unresolved_but_not_unclaimed(local_db):
    from app.services.protection_health import position_fault
    c=store.create(new())
    assert store.open_positions(UID)==[]
    c=store.change(UID,ACCOUNT,SID,0,lambda row:flow.claim_entry(row,claim="entry1",now_ms=NOW))
    assert store.known_uids()==[UID]
    row=store.open_positions(UID)[0]
    assert row.account_id==ACCOUNT and row.quantity==0 and row.protection_pending
    assert position_fault("apex",row)
    assert store.open_positions("other")==[]
