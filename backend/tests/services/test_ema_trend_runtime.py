"""Hermetic durable strategy integration; real virtual exchange, zero broker writes."""
from datetime import datetime,timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.engines.ema_trend.config import EmaTrendConfig,stable_id
from app.engines.ema_trend.contracts import Action,Bar,Campaign,Feature,Setup
from app.engines.ema_trend.state_machine import make_action
from app.services import db
from app.services.ema_trend import config_store,execution,repository as repo,scanner,snapshot
from app.services.kite_engine import fill_ledger,order_journal
from app.services.simulation.identity import sim_uid,sim_account_id
from app.services.simulation.ledger import SimLedger
from app.services.simulation.sim_client import SimulatedKiteClient
from app.services.simulation.quotes import QuoteSource
from tests.unit.simulation.sim_fakes import FakeReal,row,ist


@pytest.fixture(autouse=True)
def isolated(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"ema.db"))
    monkeypatch.setattr(db,"_available",False)
    assert db.init()
    from app.services import live_safety
    live_safety.reset_all_for_tests()
    from app.services.kite_engine import positions,state
    positions._positions.clear()
    state.reset()
    from app.services import gamma_move_positions
    gamma_move_positions.reset()
    yield


def test_config_defaults_and_cas_survive_module_state():
    initial=config_store.get("alice")
    assert initial["revision"]==0 and initial["config"]["enabled"] is False
    saved=config_store.update("alice",0,{"symbols":["NSE:INFY"],"allocation_inr":"100000"})
    assert saved["revision"]==1
    assert config_store.get("alice")["config"]["allocation_inr"]=="100000"
    assert config_store.get("bob")["revision"]==0
    with pytest.raises(repo.Conflict):
        config_store.update("alice",0,{"enabled":True})
    with pytest.raises(ValueError,match="Unknown config"):
        config_store.update("alice",1,{"is_paper":False})
    with pytest.raises(ValueError):
        config_store.update("alice",1,{"execution_mode":"LIVE"})


def test_invalid_store_is_disabled_but_not_silently_repaired():
    repo.put("alice","settings","config",{"config":{"unexpected":True},"activation_ms":1},0)
    result=config_store.response("alice")
    assert result["config"]["enabled"] is False and result["invalid"]
    assert "INVALID_PERSISTED_CONFIG" in result["blockers"]


def test_tape_does_not_renumber_and_records_every_restatement():
    def bar(i):
        return Bar(open_ms=1000+i*60000,close_ms=61000+i*60000,available_ms=61000+i*60000,
            open=100,high=101,low=99,close=100,volume=100)
    old=scanner.anchored_tape("alice","NSE:INFY:ultra_scalping:signal",[bar(1),bar(2)])
    new=scanner.anchored_tape("alice","NSE:INFY:ultra_scalping:signal",[bar(0),bar(2),bar(3)])
    assert new[0]==old[0] and [b.open_ms for b in new]==[bar(i).open_ms for i in (1,2,3)]
    # A broker correction is accepted (refusing left the symbol unscannable for good), but
    # never silently: the before/after bars are kept on the tape.
    fixed=bar(2).model_copy(update={"close":100.5})
    tape=scanner.anchored_tape("alice","NSE:INFY:ultra_scalping:signal",[fixed])
    assert [b for b in tape if b.open_ms==fixed.open_ms][0].close==100.5
    doc=scanner.repo.get("alice","tape","NSE:INFY:ultra_scalping:signal")
    scanner.anchored_tape("alice", "NSE:INFY:ultra_scalping:signal", [fixed])
    assert scanner.repo.get("alice","tape","NSE:INFY:ultra_scalping:signal") == doc
    assert doc["restatements"][-1]["open_ms"]==fixed.open_ms
    assert doc["restatements"][-1]["before"]["close"]==100 and doc["restatements"][-1]["after"]["close"]==100.5


def test_store_rollback_and_tenant_document_access():
    repo.put("alice","plan","p",{"status":"READY"},0)
    with pytest.raises(repo.NotFound):
        repo.get("bob","plan","p")
    with pytest.raises(RuntimeError):
        with repo.transaction() as conn:
            repo._put(conn,"alice","plan","uncommitted",{"status":"READY"},0)
            raise RuntimeError("crash")
    with pytest.raises(repo.NotFound):
        repo.get("alice","plan","uncommitted")


def test_transport_cannot_be_spoofed_by_paper_attribute():
    with pytest.raises(PermissionError,match="CONCRETE_VIRTUAL"):
        execution.require_virtual(SimpleNamespace(_is_paper=True,_account_id=sim_account_id("alice")),"alice")


def test_profile_session_check_uses_actual_equity_exchange(monkeypatch):
    from app.services.ema_trend import execution
    from app.core import session_calendar
    from zoneinfo import ZoneInfo

    checked = []
    def only_nse_open(day, exchange):
        checked.append(exchange)
        return exchange == "NSE"

    monkeypatch.setattr(session_calendar, "is_trading_session", only_nse_open)
    market_time = datetime(2026, 10, 16, 10, 30, tzinfo=ZoneInfo("Asia/Kolkata"))
    with pytest.raises(ValueError, match="OUTSIDE_PROFILE_ENTRY_WINDOW"):
        execution._session_check("intraday", now=market_time, exchange="BSE")
    assert checked == ["BSE"]
    execution._session_check("intraday", now=market_time, exchange="NSE")
    assert checked == ["BSE", "NSE"]


def test_live_release_scope_stays_closed():
    from app.core.release_scope import may_originate,RELEASE_ORIGINATORS
    assert not may_originate("ema_trend","alice")
    assert may_originate("ema_trend",sim_uid("alice"))
    assert "ema_trend" not in RELEASE_ORIGINATORS


@pytest.fixture
def virtual(monkeypatch):
    real=FakeReal(owner="alice")
    real._instruments.rows.append(row("INFY",1234,exchange="NSE",itype="EQ",lot=1,name="INFY",expiry=""))
    real.set_quote("NSE:INFY",100,bid=99.95,ask=100,qty=100000,age_s=0)
    ledger=SimLedger(db.connection)
    source=QuoteSource(lambda:real,owner="alice",use_websocket=False,ttl_s=0)
    client=SimulatedKiteClient("alice",lambda:real,ledger=ledger,quotes=source,clock=lambda:ist(10,16,day=(2026,10,16)))
    db.set_execution_control(uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        operator_state="RUNNING",recovery_state="CLEAN",reason="test virtual tenant",actor="pytest")
    async def paper(_):return client
    async def market(_):return real
    monkeypatch.setattr(execution,"paper_client",paper)
    monkeypatch.setattr(scanner,"market_client",market)
    monkeypatch.setattr(execution,"_session_check",lambda *_args,**_kw:None)
    # This integration drives ONLY a concrete virtual transport. The
    # production master switch remains OFF, including when the operator runs
    # pytest with STERLING_LIVE_EXECUTION=0. Other tests verify the live kill
    # switch independently. No real broker write client is available here.
    from app.core import lane_registry
    monkeypatch.setattr(lane_registry, "LIVE_EXECUTION_ENABLED", True)
    # This integration exercises canonical reservations, broker transport,
    # journal and ledger, while the independent global gate has its own tests.
    monkeypatch.setattr("app.services.execution_service.CanonicalExecutionService.is_trading_allowed",lambda *a,**kw:(True,"test virtual admission"))
    return real,client


def ready_signal():
    stamp=repo.now_ms()-10000
    bar=Bar(open_ms=stamp-60000,close_ms=stamp,available_ms=stamp,open=99,high=100,low=98,close=99.95,volume=1000000)
    f=Feature(index=300,bar=bar,ema10=99,ema21=98.5,dema50=97,atr10=2,
        st_line=97,st_direction="UP",context_ema10=99,context_ema21=98,context_st="UP",context_count=200,ready=True)
    return Setup(id="fresh-signal",symbol="NSE:INFY",mode="ultra_scalping",index=300,close_ms=stamp,
        cross_index=295,status="armed",reason="RETEST_CONFIRMED",path="retest",stop=Decimal("98"),
        ceiling=Decimal("100.30"),feature=f,config_revision=1)


def configured_signal():
    cfg=config_store.update("alice",0,{"enabled":True,"symbols":["NSE:INFY"],"modes":["ultra_scalping"],
        "allocation_inr":"100000","fee_bps":"1","slippage_bps":"1","gap_reserve_atr":"0"})
    with repo.transaction() as conn:
        stored=repo._load(conn,"alice","settings","config")
        stored["activation_ms"]=repo.now_ms()-120000
        conn.execute("UPDATE ema_trend_documents SET data_json=? WHERE owner_uid='alice' AND kind='settings'",(repo.encode(stored),))
    signal=ready_signal()
    repo.put("alice","signal",signal.id,{**signal.model_dump(mode="json"),"activation_eligible":True},0)
    return cfg,signal


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_real_virtual_exchange_canonical_fill_ledger_and_quarter_exit(virtual):
    real,client=virtual
    cfg,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    assert plan["status"]=="READY",plan
    result=await execution.arm("alice",plan["id"],plan["revision"],"test-arm")
    c=result["campaign"]
    assert c["q0"]>=4 and c["qty"]==c["q0"] and c["entry_terminal"]
    assert c["protection"]=="PAPER_MONITOR_ONLY"
    holdings=fill_ledger.holdings(sim_uid("alice"),sim_account_id("alice"))
    assert len(holdings)==1 and holdings[0].net_quantity==c["qty"]
    assert holdings[0].fees_complete
    trades=client.ledger.trades("alice")
    expected_fees=sum(Decimal(str(t["_sim"]["charges"]["total"])) for t in trades)
    assert expected_fees>0 and Decimal(c["total_fees"])==expected_fees
    assert c["first_fill_ms"]==min(t["_sim"]["fill_ms"] for t in trades)
    duplicate=await execution.arm("alice",plan["id"],plan["revision"],"test-arm")
    assert duplicate["status"]=="ALREADY_ARMED"
    assert len(await client.get_orders())==1
    closed=await execution.close_campaign("alice",c["id"],c["revision"],"reduce-quarter",25)
    after=closed["campaign"]
    assert after["qty"]==c["q0"]-c["q0"]//4
    assert len(repo.events("alice",c["id"]))>=4
    again=await execution.close_campaign("alice",c["id"],c["revision"],"reduce-quarter",25)
    assert again["status"]=="ALREADY_REQUESTED" and again["campaign"]["qty"]==after["qty"]
    assert len(await client.get_orders())==2
    action=repo.list_documents("alice","outbox")[0]
    # Replayed cumulative evidence has no additional inventory or accounting effect.
    await execution.reconcile_action("alice",action["id"],client=client)
    assert execution.public_campaign(repo.get("alice","campaign",c["id"]))["qty"]==after["qty"]
    from app.services.ema_trend.evidence import campaign_trace
    trace=campaign_trace("alice",c["id"])
    assert len(trace["actions"])==2
    buys=sum(a["confirmed_quantity"] for a in trace["actions"] if a["canonical_order"]["side"]=="BUY")
    sells=sum(a["confirmed_quantity"] for a in trace["actions"] if a["canonical_order"]["side"]=="SELL")
    assert buys-sells==after["qty"]
    assert all(a["canonical_order"]["state"]=="FILLED" for a in trace["actions"])
    assert "FILL_PROJECTION_MISMATCH" not in trace["gaps"]
    # This integration fixture has no broker dataset; evidence must say so.
    assert "DATASET_LINK_MISSING" in trace["gaps"]
    assert real.writes==[]


@pytest.mark.asyncio
async def test_manual_arming_does_not_require_auto_and_live_is_denied(virtual):
    _,signal=configured_signal()
    assert config_store.config("alice").auto_execute is False
    plan=await execution.build_plan("alice",signal.id,1)
    with pytest.raises(PermissionError,match="LIVE_EXECUTION_DISABLED"):
        await execution.arm("alice",plan["id"],1,"live-try","LIVE")
    config_store.pause("alice",True)
    with pytest.raises(repo.Conflict):
        await execution.arm("alice",plan["id"],1,"paper-paused")


def test_historical_snapshot_keeps_held_campaigns_visible():
    c=Campaign(id="c",uid=sim_uid("alice"),account_id=sim_account_id("alice"),symbol="NSE:INFY",
        mode="swing",product="CNC",config_hash="x",config_revision=1,config_snapshot={},budget=100,
        initial_stop=95,stop=95,entry_index=1)
    repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    view=snapshot.snapshot("alice",day="2025-01-01")
    assert len(view["campaigns"])==1 and view["historical_view"]


def test_disabled_scanning_never_hides_order_recovery_state():
    config_store.update("alice",0,{"enabled":False})
    repo.put("alice","scan","failed",{"status":"FAILED","errors":[{"reason":"PROVIDER_DOWN"}]},0)
    view=snapshot.snapshot("alice")
    assert view["scan"]["status"]=="FAILED" and view["capabilities"]["live"] is False


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_disabled_scanner_and_auto_do_not_stop_owned_position_exit(virtual):
    from app.services.ema_trend import runner
    real,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    opened=await execution.arm("alice",plan["id"],plan["revision"],"entry")
    c=opened["campaign"]
    config_store.update("alice",1,{"enabled":False,"auto_execute":False})
    real.set_quote("NSE:INFY",97,bid=96.95,ask=97,qty=100000,age_s=0)
    await runner.manage_campaign("alice",repo.get("alice","campaign",c["id"]),client)
    closed=execution.public_campaign(repo.get("alice","campaign",c["id"]))
    assert closed["qty"]==0 and closed["state"]=="CLOSED" and closed["reason"]=="STOP"
    assert not fill_ledger.holdings(sim_uid("alice"),sim_account_id("alice"))
    assert real.writes==[]


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_stop_reduces_confirmed_shares_while_unknown_buy_is_retained(virtual):
    from app.services.ema_trend import runner
    from app.engines.ema_trend.contracts import Vacancy
    real,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    opened=await execution.arm("alice",plan["id"],plan["revision"],"entry")
    c=opened["campaign"]
    reduced=await execution.close_campaign("alice",c["id"],c["revision"],"quarter",25)
    doc=repo.get("alice","campaign",c["id"])
    model=execution.campaign_model(doc)
    model.vacancies=[Vacancy(component="WEAK_10",qty=model.quarter,index=model.last_index)]
    pending=make_action(model,"RECLAIM_10","BUY",model.quarter,model.last_index,repo.now_ms(),Decimal("100"))
    repo.save_campaign_action("alice",execution.campaign_document(model),doc["revision"],pending.model_dump(mode="json"))
    outbox=repo.get("alice","outbox",pending.id)
    repo.put("alice","outbox",pending.id,{**outbox,"status":"UNKNOWN"},outbox["revision"])
    real.set_quote("NSE:INFY",97,bid=96.95,ask=97,qty=100000,age_s=0)
    await runner.manage_campaign("alice",repo.get("alice","campaign",c["id"]),client)
    result=execution.campaign_model(repo.get("alice","campaign",c["id"]))
    assert result.qty==0
    assert result.pending and result.pending.id==pending.id
    assert result.state=="CLOSING"
    assert repo.get("alice","outbox",pending.id)["status"]=="UNKNOWN"
    assert real.writes==[]


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_latched_flatten_closes_confirmed_shares_and_records_operator_reason(virtual,monkeypatch):
    from app.services.ema_trend import runner
    _,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    opened=await execution.arm("alice",plan["id"],plan["revision"],"entry")
    ident=opened["campaign"]["id"]
    doc=repo.get("alice","campaign",ident)
    c=execution.campaign_model(doc)
    assert c.qty>=4 and c.state=="OPEN"
    # Simulate a persisted flatten request followed by reconciliation that
    # restored state to OPEN. The independent latch must still force exit.
    c.flatten_requested=True
    repo.save_campaign_action("alice",execution.campaign_document(c),doc["revision"])
    # This acceptance isolates the operator latch from the independent timed exit.
    class BeforeSessionClose(datetime):
        @classmethod
        def now(cls,tz=None):
            return datetime.now(tz).replace(hour=11,minute=30)
    monkeypatch.setattr(runner,"datetime",BeforeSessionClose)
    await runner.manage_campaign("alice",repo.get("alice","campaign",ident),client)
    closed=execution.campaign_model(repo.get("alice","campaign",ident))
    assert closed.qty==0 and closed.state=="CLOSED"
    assert closed.reason=="FLATTEN" and closed.flatten_requested


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_external_virtual_sale_blocks_attribution_oversell(virtual):
    _,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    opened=await execution.arm("alice",plan["id"],plan["revision"],"entry")
    c=opened["campaign"]
    # A separate manual strategy sold shares. Its virtual broker fact is newer
    # than this campaign projection and must not authorize an ownership guess.
    with client.ledger._cx() as conn:
        conn.execute("UPDATE sim_positions SET quantity=1 WHERE owner='alice'")
    with pytest.raises(repo.Conflict,match="OWNED_VIRTUAL_INVENTORY"):
        await execution.close_campaign("alice",c["id"],c["revision"],"close")


@pytest.mark.asyncio
async def test_flatten_reports_unresolved_unfilled_entry_instead_of_closed():
    from app.engines.ema_trend.state_machine import make_action

    cfg=EmaTrendConfig()
    c=Campaign(id="awaiting-entry",uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        symbol="NSE:INFY",mode="swing",product="CNC",config_hash=cfg.config_hash,
        config_revision=1,config_snapshot=cfg.model_dump(mode="json"),
        budget=Decimal("250"),initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="ENTRY_PENDING")
    pending=make_action(c,"ENTRY","BUY",4,1,repo.now_ms(),Decimal("100"))
    c.state="ENTRY_PENDING"
    saved=repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    result=await execution.close_campaign("alice",c.id,saved["revision"],"flatten-with-pending-buy")
    assert result["status"]=="UNRESOLVED"
    assert result["reason"]=="PENDING_ORDER_OR_CAMPAIGN_RECONCILIATION"
    after=execution.campaign_model(repo.get("alice","campaign",c.id))
    assert after.qty==0 and after.pending and after.pending.id==pending.id
    assert after.state=="CLOSING" and after.flatten_requested
    # A delayed, eventually confirmed fill must not clear operator intent.
    from app.engines.ema_trend.state_machine import apply_fill,finalize_entry
    apply_fill(after,after.pending,"late-fill",4,Decimal("100"))
    finalize_entry(after)
    assert after.qty==4 and after.state=="CLOSING" and after.flatten_requested
    assert repo.list_documents("alice","command")==[]



@pytest.mark.asyncio
async def test_flatten_refuses_reserved_buy_before_virtual_broker_submission(virtual):
    _,client=virtual
    configured_signal()
    cfg=config_store.config("alice")
    campaign=Campaign(id="flatten-before-send",uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        symbol="NSE:INFY",mode="ultra_scalping",product="MIS",
        config_hash=cfg.config_hash,config_revision=1,
        config_snapshot=cfg.model_dump(mode="json"),budget=Decimal("250"),
        initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="CLOSING",flatten_requested=True)
    pending=make_action(campaign,"ENTRY","BUY",4,1,repo.now_ms(),Decimal("100"))
    campaign.state="CLOSING"
    campaign.reason="FLATTEN_REQUESTED_PENDING_RECONCILIATION"
    repo.put("alice","campaign",campaign.id,campaign.model_dump(mode="json"),0)
    repo.put("alice","outbox",pending.id,{"campaign_id":campaign.id,
        "action":pending.model_dump(mode="json"),"status":"RESERVED",
        "order_id":"","intent_key":"","projected_quantity":0,
        "projected_value":"0","projected_fees":"0"},0)
    with pytest.raises(repo.Conflict,match="FLATTEN_PENDING_NO_NEW_EXPOSURE"):
        await execution.submit_action("alice",campaign.id,pending.id,client=client)
    assert await client.get_orders()==[]
    assert repo.get("alice","outbox",pending.id)["status"]=="RESERVED"


@pytest.mark.parametrize("flatten_requested", [True, False])
@pytest.mark.asyncio
async def test_runner_cancels_flattened_or_retired_reserved_buy_without_submitting(virtual,monkeypatch,flatten_requested):
    from app.services.ema_trend import runner
    async def forbid_quote(*args,**kwargs):
        raise AssertionError("closed campaign must not need a quote")
    monkeypatch.setattr(execution,"quote",forbid_quote)
    _,client=virtual
    configured_signal()
    cfg=config_store.config("alice")
    campaign=Campaign(id="flatten-runner",uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        symbol="NSE:INFY",mode="ultra_scalping",product="MIS",
        config_hash=cfg.config_hash,config_revision=1,
        config_snapshot=cfg.model_dump(mode="json"),budget=Decimal("250"),
        initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="CLOSING" if flatten_requested else "ENTRY_PENDING",flatten_requested=flatten_requested)
    pending=make_action(campaign,"ENTRY","BUY",4,1,repo.now_ms(),Decimal("100"))
    campaign.state="CLOSING"
    campaign.reason="FLATTEN_REQUESTED_PENDING_RECONCILIATION"
    saved=repo.put("alice","campaign",campaign.id,campaign.model_dump(mode="json"),0)
    repo.put("alice","outbox",pending.id,{"campaign_id":campaign.id,
        "action":pending.model_dump(mode="json"),"status":"RESERVED",
        "order_id":"","intent_key":"","projected_quantity":0,
        "projected_value":"0","projected_fees":"0","expires_ms":repo.now_ms()+60000},0)
    await runner.manage_campaign("alice",saved,client)
    assert repo.get("alice","outbox",pending.id)["status"]=="CANCELLED"
    after=execution.campaign_model(repo.get("alice","campaign",campaign.id))
    assert after.qty==0 and after.pending is None and after.state=="CLOSED"
    assert await client.get_orders()==[]


@pytest.mark.asyncio
async def test_pending_emergency_close_is_not_replaced_by_second_sell(virtual):
    from app.services.ema_trend import runner
    from app.engines.ema_trend.contracts import Lot
    _,client=virtual
    cfg=EmaTrendConfig()
    c=Campaign(id="pending-emergency-close",uid=sim_uid("alice"),
        account_id=sim_account_id("alice"),symbol="NSE:INFY",mode="ultra_scalping",
        product="MIS",config_hash=cfg.config_hash,config_revision=1,
        config_snapshot=cfg.model_dump(mode="json"),budget=Decimal("250"),
        initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="CLOSING",q0=4,entry_terminal=True,
        p0=Decimal("100"),flatten_requested=True,
        lots=[Lot(fill_id="entry",qty=4,price=Decimal("100"))])
    pending=make_action(c,"FLATTEN","SELL",4,2,repo.now_ms(),Decimal("99"))
    c.pending_close=pending
    c.pending=None
    c.state="CLOSING"
    saved=repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    repo.put("alice","outbox",pending.id,{"campaign_id":c.id,
        "action":pending.model_dump(mode="json"),"status":"UNKNOWN",
        "order_id":"","intent_key":"","projected_quantity":0,
        "projected_value":"0","projected_fees":"0"},0)
    await runner.manage_campaign("alice",saved,client)
    assert len(repo.list_documents("alice","outbox"))==1
    state=execution.campaign_model(repo.get("alice","campaign",c.id))
    assert state.qty==4 and state.pending_close is not None
    assert state.flatten_requested and state.state=="CLOSING"
    assert await client.get_orders()==[]


@pytest.mark.asyncio
async def test_flatten_persists_before_unavailable_market_connection(monkeypatch):
    from app.engines.ema_trend.contracts import Lot
    cfg=EmaTrendConfig()
    c=Campaign(id="flatten-offline",uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        symbol="NSE:INFY",mode="swing",product="CNC",
        config_hash=cfg.config_hash,config_revision=1,
        config_snapshot=cfg.model_dump(mode="json"),
        budget=Decimal("250"),initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="OPEN",entry_terminal=True,q0=4,
        p0=Decimal("100"),lots=[Lot(fill_id="existing",qty=4,price=Decimal("100"))])
    saved=repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    async def disconnected(*_args,**_kwargs):
        raise ConnectionError("market unavailable")
    monkeypatch.setattr(execution,"paper_client",disconnected)
    result=await execution.close_campaign("alice",c.id,saved["revision"],"offline-flatten")
    assert result["status"]=="UNRESOLVED"
    assert result["reason"]=="FLATTEN_RECORDED_MARKET_DATA_UNAVAILABLE"
    restored=execution.campaign_model(repo.get("alice","campaign",c.id))
    assert restored.flatten_requested and restored.qty==4
    assert repo.list_documents("alice","outbox")==[]


@pytest.mark.asyncio
async def test_flatten_during_pending_sell_latches_close_request():
    from app.engines.ema_trend.contracts import Lot
    cfg=EmaTrendConfig()
    c=Campaign(id="pending-reduction",uid=sim_uid("alice"),account_id=sim_account_id("alice"),
        symbol="NSE:INFY",mode="swing",product="CNC",config_hash=cfg.config_hash,
        config_revision=1,config_snapshot=cfg.model_dump(mode="json"),
        budget=Decimal("250"),initial_stop=Decimal("95"),stop=Decimal("95"),
        entry_index=1,state="OPEN",q0=4,p0=Decimal("100"),
        entry_terminal=True,lots=[Lot(fill_id="initial",qty=4,price=Decimal("100"))])
    from app.engines.ema_trend.state_machine import make_action
    reduction=make_action(c,"REDUCE","SELL",1,2,repo.now_ms(),Decimal("105"))
    saved=repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    result=await execution.close_campaign("alice",c.id,saved["revision"],"flatten-pending-sell")
    assert result["status"]=="UNRESOLVED"
    assert result["reason"]=="PENDING_SELL_REQUIRES_RECONCILIATION"
    restored=execution.campaign_model(repo.get("alice","campaign",c.id))
    assert restored.flatten_requested and restored.pending and restored.pending.id==reduction.id
    assert restored.qty==4


def test_mark_risk_includes_open_losses_and_latches_peak_drawdown():
    from app.engines.ema_trend.contracts import Lot
    cfg=EmaTrendConfig(allocation_inr=100000,fee_bps=0,slippage_bps=0)
    c=Campaign(id="risk-c",uid=sim_uid("alice"),account_id=sim_account_id("alice"),symbol="NSE:INFY",
        mode="swing",product="CNC",config_hash="h",config_revision=1,config_snapshot=cfg.model_dump(mode="json"),
        budget=250,initial_stop=90,stop=90,entry_index=1,state="OPEN",q0=1000,p0=100,r_price=10,
        entry_terminal=True,lots=[Lot(fill_id="f",qty=1000,price=100)])
    repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    assert "OPEN_EXPOSURE_MARK_UNKNOWN" in execution._risk_blockers("alice",cfg)
    execution.record_mark("alice",c.id,110)
    assert execution._risk_blockers("alice",cfg)==[]
    # Still above initial capital, but >5% below the observed equity peak.
    execution.record_mark("alice",c.id,104)
    assert "ALLOCATION_DRAWDOWN_BREAKER" in execution._risk_blockers("alice",cfg)
    execution.record_mark("alice",c.id,111)
    assert "ALLOCATION_DRAWDOWN_BREAKER" in execution._risk_blockers("alice",cfg)


def test_daily_breaker_counts_open_mtm_and_unknown_mark_never_resets_latch():
    from app.engines.ema_trend.contracts import Lot
    cfg=EmaTrendConfig(allocation_inr=100000,fee_bps=0,slippage_bps=0)
    c=Campaign(id="daily-c",uid=sim_uid("alice"),account_id=sim_account_id("alice"),symbol="NSE:INFY",
        mode="ultra_scalping",product="MIS",config_hash="h",config_revision=1,config_snapshot=cfg.model_dump(mode="json"),
        budget=250,initial_stop=90,stop=90,entry_index=1,state="OPEN",q0=1000,p0=100,r_price=10,
        entry_terminal=True,lots=[Lot(fill_id="f",qty=1000,price=100)])
    repo.put("alice","campaign",c.id,c.model_dump(mode="json"),0)
    execution.record_mark("alice",c.id,100)
    assert execution._risk_blockers("alice",cfg)==[]
    execution.record_mark("alice",c.id,98.9)
    assert "DAILY_LOSS_BREAKER" in execution._risk_blockers("alice",cfg)
    execution.record_mark("alice",c.id,100,at_ms=repo.now_ms()-100000)
    assert "OPEN_EXPOSURE_MARK_STALE" in execution._risk_blockers("alice",cfg)
    execution.record_mark("alice",c.id,100)
    assert "DAILY_LOSS_BREAKER" in execution._risk_blockers("alice",cfg)


@pytest.mark.asyncio
async def test_historical_replay_is_durable_deterministic_and_never_reads_market(monkeypatch):
    from app.services.ema_trend import replay
    import asyncio
    config_store.update("alice",0,{"symbols":["NSE:INFY"],"modes":["ultra_scalping"],"allocation_inr":"100000"})
    def bars(n,start,step):
        return [Bar(open_ms=start+i*step,close_ms=start+(i+1)*step,available_ms=start+(i+1)*step,
            open=100,high=101,low=99,close=100,volume=10000) for i in range(n)]
    start=int(ist(9,15,day=(2026,10,16)).timestamp()*1000)
    signal=bars(300,start,60000)
    context=bars(110,start-110*300000,300000)
    async def forbidden(*a,**kw):raise AssertionError("historical replay read current market")
    monkeypatch.setattr(scanner,"market_client",forbidden)
    run=replay.start("alice","NSE:INFY","ultra_scalping",signal,context,1)
    await replay._tasks[run["id"]]
    result=repo.get("alice","run",run["id"])
    assert result["status"]=="COMPLETED",result
    assert result["result"]["evidence_status"]=="INCONCLUSIVE"
    assert result["result"]["live_eligible"] is False
    again=replay.start("alice","NSE:INFY","ultra_scalping",signal,context,1)
    assert again["id"]==run["id"]
    assert repo.list_documents("alice","campaign")==[]


def test_full_database_backup_restores_ema_documents_events_and_owner_isolation(tmp_path,monkeypatch):
    """Use the shipped full SQLite backup/restore, never the operator database."""
    from pathlib import Path
    from app.services.snapback_backup import create_backup,restore_backup
    config_store.update("alice",0,{"symbols":["NSE:TCS"],"allocation_inr":"100000"})
    repo.put("alice","campaign","restore-campaign",{"state":"OPEN","qty":17},0)
    repo.put("alice","outbox","restore-order",{"status":"UNKNOWN","order_id":"virtual-only"},0)
    repo.event("alice","restore-fill","restore-campaign","FILL",{"quantity":17})
    backup=create_backup(source_db=Path(db._DB_PATH),backup_root=tmp_path/"backup",freeze_record=None)
    restored=tmp_path/"restored.db"
    restore_backup(backup_db=backup.db_path,checksum_path=backup.checksum_path,destination_db=restored)
    monkeypatch.setattr(db,"_DB_PATH",str(restored))
    monkeypatch.setattr(db,"_available",False)
    assert db.init()
    assert config_store.get("alice")["config"]["symbols"]==["NSE:TCS"]
    assert repo.get("alice","campaign","restore-campaign")["qty"]==17
    assert repo.get("alice","outbox","restore-order")["status"]=="UNKNOWN"
    assert len(repo.events("alice","restore-campaign"))==1
    with pytest.raises(repo.NotFound):
        repo.get("bob","campaign","restore-campaign")


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_known_rejected_reduction_escalates_to_closing_without_duplicate_order(virtual,monkeypatch):
    _,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    armed=await execution.arm("alice",plan["id"],plan["revision"],"entry-reject-test")
    document=repo.get("alice","campaign",armed["campaign"]["id"])
    c=execution.campaign_model(document)
    action=make_action(c,"WEAK_10","SELL",c.quarter,c.last_index,repo.now_ms(),Decimal("99.95"))
    repo.save_campaign_action("alice",execution.campaign_document(c),document["revision"],action.model_dump(mode="json"))
    outbox=repo.get("alice","outbox",action.id)
    repo.put("alice","outbox",action.id,{**outbox,"status":"REJECTED"},outbox["revision"])
    result=await execution.reconcile_action("alice",action.id,client=client)
    assert result["state"]=="CLOSING" and result["reason"]=="RISK_EXIT"
    assert result["qty"]==armed["campaign"]["qty"] and not result["pending"]
    assert len(await client.get_orders())==1  # reconciliation did not retry the rejected reduction


def test_provenance_freezes_parent_config_and_ignores_supplied_identity():
    first=config_store.update("alice",0,{"symbols":["NSE:INFY"],"allocation_inr":"100000"})
    signal=repo.put("alice","signal","audit-signal",{"mode":"swing","config_revision":first["revision"],
        "provenance":{"owner_uid":"bob","live_eligible":True}},0)
    origin=signal["provenance"]["origin"]
    assert signal["provenance"]["owner_uid"]=="alice"
    assert signal["provenance"]["live_eligible"] is False
    assert origin["config_revision"]==1 and len(origin["runtime_source_sha256"])==64
    config_store.update("alice",1,{"symbols":["NSE:TCS"],"allocation_inr":"200000"})
    plan=repo.put("alice","plan","audit-plan",{"signal_id":"audit-signal","mode":"swing"},0)
    assert plan["provenance"]["origin"]==origin
    projected=repo.put("alice","signal","audit-signal",{"status":"EXPIRED"},signal["revision"])
    assert projected["provenance"]["origin"]==origin
    repo.put("alice","campaign","audit-campaign",{"plan_id":"audit-plan"},0)
    repo.event("alice","audit-event","audit-campaign","FILL",{"quantity":1})
    assert repo.events("alice","audit-campaign")[0]["data"]["provenance"]["origin"]==origin
    assert repo.get("alice","settings","config")["provenance"]["origin"]["config_revision"]==2


def test_legacy_artifacts_are_not_relabelled_as_new_origin():
    with repo.transaction() as conn:
        repo._put(conn,"alice","signal","legacy",{"mode":"swing"},0)
        raw=repo._load(conn,"alice","signal","legacy")
        raw.pop("provenance")
        conn.execute("UPDATE ema_trend_documents SET data_json=? WHERE id='legacy'",(repo.encode(raw),))
    saved=repo.put("alice","signal","legacy",{"status":"EXPIRED"},1)
    assert saved["provenance"]["origin"] is None
    assert saved["provenance"]["origin_status"]=="LEGACY_ORIGIN_UNVERIFIED"
    child=repo.put("alice","plan","legacy-plan",{"signal_id":"legacy"},0)
    assert child["provenance"]["origin"] is None
    assert child["provenance"]["origin_status"]=="PARENT_ORIGIN_UNVERIFIED"


@pytest.mark.asyncio
async def test_scan_persists_dataset_link_and_export_keeps_manifest(virtual,monkeypatch):
    from app.engines.ema_trend import features,setups
    real,_=virtual
    configured_signal()
    signal=ready_signal().model_copy(update={"id":"dataset-linked-signal"})
    async def history(*args,**kwargs):
        return [signal.feature.bar]
    monkeypatch.setattr(scanner,"fetch_bars",history)
    monkeypatch.setattr(features,"build_features",lambda *args:[signal.feature])
    monkeypatch.setattr(setups,"evaluate_setups",lambda *args,**kwargs:[signal])
    result=await scanner.scan_symbol("alice","NSE:INFY","ultra_scalping",client=real)
    dataset=repo.get("alice","dataset",result["dataset_id"])
    stored=repo.get("alice","signal",signal.id)
    assert stored["dataset_id"]==dataset["id"]
    assert stored["dataset_sha256"]==dataset["manifest"]["content_sha256"]
    assert stored["provenance"]["origin"]["dataset_sha256"]==stored["dataset_sha256"]
    assert snapshot.export("alice")["datasets"][0]["id"]==dataset["id"]


def test_supervision_health_tracks_errors_staleness_and_recovery(monkeypatch):
    from app.services.ema_trend import health
    now=100000
    monkeypatch.setattr(repo,"now_ms",lambda:now)
    assert health.summary("alice")["status"]=="UNKNOWN"
    initial=health.record("alice",{"errors":[]})
    assert health.summary("alice")["status"]=="RUNNING"
    now+=1000
    assert health.record("alice",{"errors":[]})["revision"]==initial["revision"]
    health.record("alice",{"errors":[{"reason":"QUOTE_UNAVAILABLE"}]})
    assert health.summary("alice")["status"]=="DEGRADED"
    assert health.summary("bob")["status"]=="UNKNOWN"
    now+=31000
    assert health.summary("alice")["status"]=="STALE"
    health.record("alice",{"errors":[]})
    assert health.summary("alice")["status"]=="RUNNING"


@pytest.mark.asyncio
async def test_changed_rule_signal_cannot_open_new_paper_exposure(virtual,monkeypatch):
    _,signal=configured_signal()
    monkeypatch.setattr(execution,"descriptor",lambda:{"rule_hash":"different-build-rules"})
    plan=await execution.build_plan("alice",signal.id,1)
    assert plan["status"]=="BLOCKED"
    assert "SIGNAL_RULE_IDENTITY_UNVERIFIED_OR_CHANGED" in plan["blockers"]
    assert len(await virtual[1].get_orders())==0


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_changed_rule_campaign_still_allows_owned_sell_reduction(virtual,monkeypatch):
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    armed=await execution.arm("alice",plan["id"],plan["revision"],"rule-change-entry")
    c=armed["campaign"]
    monkeypatch.setattr(execution,"descriptor",lambda:{"rule_hash":"changed-after-entry"})
    closed=await execution.close_campaign("alice",c["id"],c["revision"],"rule-change-close")
    assert closed["campaign"]["qty"]==0 and closed["campaign"]["state"]=="CLOSED"


@pytest.mark.asyncio
@pytest.mark.parametrize("failure",[False,True])
async def test_runner_persists_completed_or_failed_supervision_cycle(monkeypatch,failure):
    import asyncio
    from app.services.ema_trend import runner,health
    config_store.update("alice",0,{"enabled":False})
    async def run(owner):
        assert owner=="alice"
        if failure:
            raise ValueError("MARKET_FEED_UNAVAILABLE")
        return {"status":"PAPER_ONLY","errors":[]}
    async def finish(*args):
        raise asyncio.CancelledError()
    monkeypatch.setattr(runner,"run_user",run)
    monkeypatch.setattr(runner.asyncio,"sleep",finish)
    with pytest.raises(asyncio.CancelledError):
        await runner.run_loop()
    report=health.summary("alice")
    assert report["status"]==("DEGRADED" if failure else "RUNNING")
    if failure:
        assert report["errors"][0]["reason"]=="MARKET_FEED_UNAVAILABLE"


@pytest.mark.kite_features('alice', 'default')
@pytest.mark.asyncio
async def test_changed_rule_campaign_cannot_submit_a_reserved_add(virtual,monkeypatch):
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    armed=await execution.arm("alice",plan["id"],plan["revision"],"change-add-entry")
    document=repo.get("alice","campaign",armed["campaign"]["id"])
    c=execution.campaign_model(document)
    action=make_action(c,"RECLAIM_10","BUY",1,c.last_index,repo.now_ms(),Decimal("100"))
    repo.save_campaign_action("alice",execution.campaign_document(c),document["revision"],action.model_dump(mode="json"))
    monkeypatch.setattr(execution,"descriptor",lambda:{"rule_hash":"different-after-reservation"})
    with pytest.raises(repo.Conflict,match="CAMPAIGN_RULE_IDENTITY"):
        await execution.submit_action("alice",c.id,action.id,client=virtual[1])
    assert len(await virtual[1].get_orders())==1
    assert repo.get("alice","outbox",action.id)["status"]=="RESERVED"


@pytest.mark.asyncio
async def test_operations_reads_only_owner_virtual_campaigns_without_changing_books(virtual):
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    opened=await execution.arm("alice",plan["id"],plan["revision"],"ops-paper-entry")
    before=await virtual[1].get_orders()
    paper=snapshot.operations("alice")
    assert paper["status"]=="AVAILABLE" and paper["execution_mode"]=="PAPER"
    assert paper["live_eligible"] is False
    assert paper["campaigns"][0]["qty"]==opened["campaign"]["qty"]
    assert snapshot.operations("bob")["campaigns"]==[]
    assert await virtual[1].get_orders()==before
    assert virtual[0].writes==[]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind",["FUT","CE","PE"])
@pytest.mark.parametrize("venue",["NFO","BFO"])
async def test_exact_derivative_contract_uses_canonical_whole_lot_orders(virtual,kind,venue):
    real,client=virtual
    name="TEST99DECFUT" if kind=="FUT" else f"TEST99DEC100{kind}"
    key=f"{venue}:{name}"
    real._instruments.rows.append(row(name,987654,exchange=venue,itype=kind,lot=25,name="TEST",expiry="2099-12-31"))
    real.set_quote(key,100,bid=99.95,ask=100,qty=100000,age_s=0)
    configured_signal()
    current=config_store.get("alice")
    updated=config_store.update("alice",current["revision"],{"symbols":[key]})
    with repo.transaction() as conn:
        value=repo._load(conn,"alice","settings","config")
        value["activation_ms"]=repo.now_ms()-120000
        conn.execute("UPDATE ema_trend_documents SET data_json=? WHERE owner_uid='alice' AND kind='settings'",(repo.encode(value),))
    signal=ready_signal().model_copy(update={"id":f"derivative-{kind}","symbol":key,"config_revision":updated["revision"]})
    repo.put("alice","signal",signal.id,{**signal.model_dump(mode="json"),"activation_eligible":True},0)
    plan=await execution.build_plan("alice",signal.id,updated["revision"])
    assert plan["status"]=="READY",plan["blockers"]
    assert plan["quantity"]%25==0 and plan["quantity"]>=100
    opened=await execution.arm("alice",plan["id"],plan["revision"],f"{kind}-entry")
    c=opened["campaign"]
    assert c["lot_size"]==25 and c["instrument_type"]==kind and c["product"]=="MIS"
    reduced=await execution.close_campaign("alice",c["id"],c["revision"],f"{kind}-quarter",25)
    assert reduced["campaign"]["qty"]==c["q0"]-c["quarter"]
    after=reduced["campaign"]
    closed=await execution.close_campaign("alice",c["id"],after["revision"],f"{kind}-close")
    assert closed["campaign"]["qty"]==0
    assert all(o["quantity"]%25==0 for o in await client.get_orders())
    assert real.writes==[]


@pytest.mark.asyncio
async def test_derivative_contract_metadata_change_blocks_arm_without_an_order(virtual):
    real,client=virtual
    key="NFO:TEST99DEC100CE"
    instrument=row("TEST99DEC100CE",99123,exchange="NFO",itype="CE",lot=25,name="TEST",expiry="2099-12-31")
    real._instruments.rows.append(instrument)
    real.set_quote(key,100,bid=99.95,ask=100,qty=100000,age_s=0)
    configured_signal()
    config_store.update("alice",1,{"symbols":[key]})
    with repo.transaction() as conn:
        value=repo._load(conn,"alice","settings","config");value["activation_ms"]=repo.now_ms()-120000
        conn.execute("UPDATE ema_trend_documents SET data_json=? WHERE owner_uid='alice' AND kind='settings'",(repo.encode(value),))
    signal=ready_signal().model_copy(update={"id":"changing-contract","symbol":key,"config_revision":2})
    repo.put("alice","signal",signal.id,signal.model_dump(mode="json"),0)
    plan=await execution.build_plan("alice",signal.id,2)
    assert plan["status"]=="READY",plan["blockers"]
    instrument["tick_size"]=.1
    with pytest.raises(repo.Conflict,match="CONTRACT_METADATA_CHANGED"):
        await execution.arm("alice",plan["id"],plan["revision"],"no-stale-metadata")
    assert await client.get_orders()==[]



def test_snapshot_filters_profile_in_sql_before_1000_row_limit():
    """Other modes' recent updates must not hide all intraday/swing setups."""
    import json

    def document(ident, mode, updated):
        data = json.dumps({
            "id": ident, "mode": mode, "status": "watching",
            "close_ms": 1_760_000_000_000, "updated_ms": updated,
        })
        return ("alice", "signal", ident, 1, "watching", updated, updated, data)

    with repo.transaction() as conn:
        conn.executemany(
            """INSERT INTO ema_trend_documents
               (owner_uid,kind,id,revision,status,created_ms,updated_ms,data_json)
               VALUES (?,?,?,?,?,?,?,?)""",
            [document(f"swing-{i:04d}", "swing", 1000 + i) for i in range(1100)]
            + [document(f"intraday-{i}", "intraday", i + 1) for i in range(3)]
            + [("bob", "signal", "other-user", 1, "watching", 100_000, 100_000,
                json.dumps({"id": "other-user", "mode": "intraday", "close_ms": 1_760_000_000_000}))],
        )

    all_modes = snapshot.snapshot("alice")
    assert len(all_modes["rows"]) == 1000
    assert all(row["mode"] == "swing" for row in all_modes["rows"])
    assert all_modes["next_cursor"] == 1000

    intraday = snapshot.snapshot("alice", mode="intraday")
    assert {row["id"] for row in intraday["rows"]} == {
        "intraday-0", "intraday-1", "intraday-2",
    }
    assert intraday["next_cursor"] is None
    assert "other-user" not in {row["id"] for row in intraday["rows"]}

    swing = snapshot.snapshot("alice", mode="swing")
    assert len(swing["rows"]) == 1000
    assert swing["next_cursor"] == 1000
    following = snapshot.snapshot("alice", mode="swing", cursor=1000)
    assert len(following["rows"]) == 100
    assert following["next_cursor"] is None

    with pytest.raises(ValueError, match="INVALID_EMA_MODE"):
        repo.list_signals_by_mode("alice", "undefined")


def test_index_and_stock_universe_is_explicit_and_preserved_when_stocks_disabled():
    cfg=EmaTrendConfig(scan_indices=["NIFTY 50","NIFTY BANK","SENSEX"],
                       symbols=["NSE:TCS","NSE:INFY"],scan_stocks_enabled=False)
    assert scanner.watch_symbols(cfg)==[
        "NSE:NIFTY 50","NSE:NIFTY BANK","BSE:SENSEX"]
    cfg.scan_stocks_enabled=True
    assert scanner.watch_symbols(cfg)[-2:]==["NSE:TCS","NSE:INFY"]
    with pytest.raises(ValueError,match="unsupported or duplicate"):
        EmaTrendConfig(scan_indices=["NIFTY 50","NIFTY 50"])
    with pytest.raises(ValueError,match="unsupported or duplicate"):
        EmaTrendConfig(scan_indices=["NIFTY", "SENSEX"])


async def test_index_spot_requires_exact_broker_master_and_cannot_create_a_trade_plan():
    class Master:
        def __init__(self,token):self.token=token
        async def load(self, exchange):
            assert exchange=="NSE"
            return [{"exchange":"NSE","tradingsymbol":"NIFTY 50",
                     "segment":"INDICES","instrument_token":self.token}]
    index=await scanner.index_watch_metadata(
        "NSE:NIFTY 50",SimpleNamespace(_instruments=Master(256265)))
    assert index.token==256265 and index.as_meta()["instrument_type"]=="INDEX"
    with pytest.raises(ValueError,match="INDEX_SPOT_BROKER_MASTER_NOT_VERIFIED"):
        await scanner.index_watch_metadata(
            "NSE:NIFTY 50",SimpleNamespace(_instruments=Master(123456)))

    repo.put("alice","signal","index-watch",
             {"id":"index-watch","symbol":"NSE:NIFTY 50","mode":"swing",
              "watch_only":True,"signal_source":"INDEX_SPOT_WATCH_ONLY"},0)
    with pytest.raises(ValueError,match="INDEX_SPOT_WATCH_ONLY_NO_ORDERS"):
        await execution.build_plan("alice","index-watch",0)


@pytest.mark.asyncio
async def test_original_scheduler_ignores_retired_config_and_signals(monkeypatch):
    from app.services.ema_trend import runner
    from app.services.kite_engine import state
    modes = ['swing', 'intraday', 'scalping', 'ultra_scalping']
    settings = config_store.update('alice', 0, {'enabled': True, 'auto_execute': True,
        'symbols': ['NSE:INFY'], 'modes': modes})
    for mode in modes:
        repo.put('alice', 'signal', mode, {'mode': mode, 'status': 'armed', 'config_revision': 1}, 0)
    scans, plans = [], []
    async def record_scan(uid, selected, revision):
        scans.append(selected)
    monkeypatch.setattr(scanner, 'start_scan', record_scan)
    monkeypatch.setattr(state, 'get_config', lambda uid: SimpleNamespace(auto_execute=True))
    async def plan(uid, ident, revision):
        plans.append(ident)
        return {'id': 'blocked-original', 'status': 'BLOCKED', 'blockers': [], 'revision': 1}
    monkeypatch.setattr(execution, 'build_plan', plan)
    runner._last_scan.pop('alice', None)
    result = await runner.run_user('alice')
    assert result['errors'] == []
    assert scans == [['swing']]
    assert plans == ['swing']
    assert config_store.get('alice')['config']['modes'] == modes


def _queued_replay_for_recovery(uid="alice", ident="recovery", **changes):
    from app.services.ema_trend import replay
    return repo.put(uid, "run", ident, {
        "status": "QUEUED", "tenant_kind": "REPLAY", "live_capable": False,
        "execution_source_sha256": replay.source_identity()["runtime_source_sha256"],
        "attempts": 0, **changes,
    }, 0)


def test_replay_claim_heartbeat_and_stale_publication_fence(monkeypatch):
    from app.services.ema_trend import replay

    clock = [1000]
    monkeypatch.setattr(repo, "now_ms", lambda: clock[0])
    _queued_replay_for_recovery()
    first = replay._claim("alice", "recovery", "old-token")
    assert first["attempts"] == 1
    assert replay._claim("alice", "recovery", "competing-token") is None
    clock[0] += 1000
    assert replay._heartbeat("alice", "recovery", "old-token")
    clock[0] += replay.LEASE_MS + 1
    assert not replay._finish("alice", "recovery", "old-token", {"status": "COMPLETED"})
    second = replay._claim("alice", "recovery", "new-token")
    assert second["attempts"] == 2
    assert not replay._finish("alice", "recovery", "old-token", {"status": "FAILED"})
    assert replay._finish("alice", "recovery", "new-token", {"status": "COMPLETED", "result": {"test": True}})
    assert repo.get("alice", "run", "recovery")["result"] == {"test": True}
    assert replay._claim("alice", "recovery", "later") is None


def test_replay_recovery_retry_bound_and_source_identity(monkeypatch):
    from app.services.ema_trend import replay

    monkeypatch.setattr(repo, "now_ms", lambda: 2000)
    _queued_replay_for_recovery(ident="exhausted", status="RUNNING",
                               lease_until_ms=1000, attempts=replay.MAX_ATTEMPTS)
    _queued_replay_for_recovery(ident="changed", execution_source_sha256="older")
    assert replay._claim("alice", "exhausted", "token") is None
    assert repo.get("alice", "run", "exhausted")["error"] == "REPLAY_RETRY_LIMIT_EXCEEDED"
    assert replay._claim("alice", "changed", "token") is None
    assert repo.get("alice", "run", "changed")["error"] == "REPLAY_SOURCE_CHANGED_OR_UNVERIFIED"


def test_replay_cancel_and_reset_fence_are_owner_scoped():
    from app.services.ema_trend import replay

    _queued_replay_for_recovery()
    assert replay._claim("alice", "recovery", "old")
    with pytest.raises(repo.NotFound):
        replay.cancel("bob", "recovery")
    cancelled = replay.cancel("alice", "recovery")
    assert cancelled["status"] == "CANCELLED"
    assert not replay._heartbeat("alice", "recovery", "old")
    assert not replay._finish("alice", "recovery", "old", {"status": "COMPLETED"})
    assert replay.cancel("alice", "recovery")["revision"] == cancelled["revision"]
    # Simulate deletion and recreation of the deterministic ID. Revision alone
    # is insufficient to fence an earlier worker after this ABA sequence.
    with repo.transaction() as conn:
        conn.execute("DELETE FROM ema_trend_documents WHERE owner_uid=? AND kind='run' AND id=?",
                     ("alice", "recovery"))
    _queued_replay_for_recovery()
    assert replay._claim("alice", "recovery", "new")
    assert not replay._finish("alice", "recovery", "old", {"status": "COMPLETED"})
    assert repo.get("alice", "run", "recovery")["lease_token"] == "new"


def test_recovery_selection_excludes_healthy_and_terminal_jobs(monkeypatch):
    from app.services.ema_trend import replay

    monkeypatch.setattr(repo, "now_ms", lambda: 1000)
    _queued_replay_for_recovery(ident="queued")
    _queued_replay_for_recovery(ident="expired", status="RUNNING", lease_until_ms=1000)
    _queued_replay_for_recovery(ident="healthy", status="RUNNING", lease_until_ms=1001)
    _queued_replay_for_recovery(ident="complete", status="COMPLETED")
    assert set(replay._recoverable()) == {("alice", "queued"), ("alice", "expired")}


def test_replay_retry_is_owner_scoped_idempotent_and_keeps_parent_immutable():
    from app.services.ema_trend import replay
    config = EmaTrendConfig()
    parent = _queued_replay_for_recovery(
        status="FAILED", mode="swing", symbol="NSE:INFY",
        config=config.model_dump(mode="json"), config_hash=config.config_hash,
        config_revision=1, bars=[], context_bars=[], dataset_manifest={"test": True},
        error="PROCESS_RESTARTED", attempts=3,
    )
    with pytest.raises(repo.NotFound):
        replay.retry("bob", "recovery")
    child = replay.retry("alice", "recovery")
    assert child["id"] != parent["id"]
    assert child["retry_of"] == parent["id"]
    assert child["retry_of_revision"] == parent["revision"]
    assert child["status"] == "QUEUED" and child["attempts"] == 0
    assert child["live_capable"] is False
    assert replay.retry("alice", "recovery")["id"] == child["id"]
    assert repo.get("alice", "run", "recovery") == parent
    with pytest.raises(repo.Conflict, match="REPLAY_RETRY_REQUIRES_TERMINAL_FAILURE"):
        replay.retry("alice", child["id"])


def test_replay_retry_refuses_changed_source_and_unfrozen_inputs():
    from app.services.ema_trend import replay
    _queued_replay_for_recovery(ident="changed", status="FAILED", mode="swing",
                               execution_source_sha256="older")
    _queued_replay_for_recovery(ident="legacy", status="FAILED", mode="swing")
    with pytest.raises(repo.Conflict, match="REPLAY_SOURCE_CHANGED_RESUBMIT_REQUIRED"):
        replay.retry("alice", "changed")
    with pytest.raises(repo.Conflict, match="REPLAY_FROZEN_INPUTS_UNAVAILABLE"):
        replay.retry("alice", "legacy")


def test_replay_compute_refuses_changed_frozen_config():
    from app.services.ema_trend import replay
    config = EmaTrendConfig()
    with pytest.raises(ValueError, match="REPLAY_CONFIG_HASH_MISMATCH"):
        replay._compute("alice", "run", {"config": config.model_dump(mode="json"),
                                         "config_hash": "unmatched"})


def test_replay_export_never_exposes_lease_token():
    _queued_replay_for_recovery(status="RUNNING", lease_token="private-worker-token")
    exported = snapshot.export("alice")
    assert len(exported["runs"]) == 1
    assert "lease_token" not in exported["runs"][0]


@pytest.mark.asyncio
async def test_replay_uncertain_publication_never_attempts_second_terminal_write(monkeypatch):
    from app.services.ema_trend import replay
    calls=[]
    monkeypatch.setattr(replay,"_claim",lambda *args:{"status":"RUNNING"})
    monkeypatch.setattr(replay,"_compute",lambda *args:{"result":"fixture"})
    def finish(uid,ident,token,changes):
        calls.append(changes)
        raise RuntimeError("simulated uncertain commit")
    monkeypatch.setattr(replay,"_finish",finish)
    await replay._run("alice","fixture")
    assert len(calls)==1
    assert calls[0]["status"]=="COMPLETED"


@pytest.mark.asyncio
async def test_replay_computation_error_has_single_failed_publication(monkeypatch):
    from app.services.ema_trend import replay
    calls=[]
    monkeypatch.setattr(replay,"_claim",lambda *args:{"status":"RUNNING"})
    def compute(*args):
        raise ValueError("fixture computation failed")
    monkeypatch.setattr(replay,"_compute",compute)
    monkeypatch.setattr(replay,"_finish",lambda uid,ident,token,changes:calls.append(changes))
    await replay._run("alice","fixture")
    assert calls==[{"status":"FAILED","error":"fixture computation failed"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("cancellations", [1, 3])
@pytest.mark.parametrize("worker_fails", [False, True])
async def test_cancelled_worker_retains_local_slot_until_thread_drained(monkeypatch, cancellations, worker_fails):
    import asyncio
    from threading import Event
    from app.services.ema_trend import replay
    started,release=Event(),Event()
    calls=[]
    monkeypatch.setattr(replay,"_claim",lambda *args:{"status":"RUNNING"})
    def compute(*args):
        started.set()
        assert release.wait(5)
        if worker_fails:
            raise ValueError("fixture computation failed after cancellation")
        return {"result":"fixture"}
    monkeypatch.setattr(replay,"_compute",compute)
    monkeypatch.setattr(replay,"_finish",lambda *args:calls.append(args))
    task=asyncio.create_task(replay._run("alice","fixture"))
    try:
        assert await asyncio.to_thread(started.wait,2)
        for _ in range(cancellations):
            task.cancel()
            await asyncio.sleep(0)
            assert not task.done()
    finally:
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not calls


@pytest.mark.kite_features("alice","default")
@pytest.mark.asyncio
@pytest.mark.parametrize("stage",["fill","fees"])
async def test_refused_signed_accounting_does_not_advance_paper_campaign(virtual,monkeypatch,stage):
    real,client=virtual
    _,signal=configured_signal()
    plan=await execution.build_plan("alice",signal.id,1)
    assert plan["status"]=="READY",plan
    if stage=="fill":
        monkeypatch.setattr(fill_ledger,"record",lambda **kw:
            SimpleNamespace(reconciliation_required=True,reason="inventory_product_conflict"))
        expected="VIRTUAL_SIGNED_LEDGER_RECONCILIATION_REQUIRED"
    else:
        monkeypatch.setattr(fill_ledger,"apply_fees",lambda **kw:None)
        expected="VIRTUAL_SIGNED_FEE_RECONCILIATION_REQUIRED"
    with pytest.raises(ValueError,match=expected):
        await execution.arm("alice",plan["id"],plan["revision"],"refused-accounting")
    [campaign]=repo.list_documents("alice","campaign")
    [action]=repo.list_documents("alice","outbox")
    assert execution.public_campaign(campaign)["qty"]==0
    assert action["projected_quantity"]==0
    assert order_journal.get(action["intent_key"]).projection_pending
    assert len(await client.get_orders())==1 and real.writes==[]


def test_verified_cash_tick_roll_preserves_anchor_and_contract_guards():
    key = "NSE:INFY:swing:signal"
    before = dict(exchange="NSE", segment="NSE", instrument_type="EQ", tradingsymbol="INFY",
                  instrument_token=408065, lot_size=1, expiry="", tick_size=.05)
    after = dict(before, tick_size=.1)
    bar = Bar(open_ms=1000, close_ms=61000, available_ms=61000,
              open=100, high=101, low=99, close=100, volume=100)
    scanner.anchored_tape("alice", key, [bar], before)
    with pytest.raises(ValueError, match="METADATA_CHANGED"):
        scanner.anchored_tape("alice", key, [bar], after)
    changes = []
    assert scanner.anchored_tape("alice", key, [bar], after, tick_changes=changes) == [bar]
    assert changes[0]["last_prior_close_ms"] == 61000
    assert changes[0]["previous"] == .05 and changes[0]["current"] == .1
    again = []
    scanner.anchored_tape("alice", key, [bar], after, tick_changes=again)
    assert again == changes
    for mutation in (dict(instrument_token=1), dict(lot_size=2), dict(tick_size=0)):
        with pytest.raises(ValueError, match="METADATA_CHANGED"):
            scanner.anchored_tape("alice", key, [bar], dict(after, **mutation), tick_changes=[])


def test_setup_batch_preserves_session_order_and_rolls_back_on_error():
    rows = [("new", {"mode":"swing", "close_ms":3000}), ("old", {"mode":"swing", "close_ms":1000})]
    repo.save_signal_batch("alice", rows)
    repo.save_signal_batch("alice", rows[1:])
    assert [v["id"] for v in repo.list_signals_by_mode("alice","swing")] == ["new","old"]
    assert not repo.list_signals_by_mode("bob","swing")
    with pytest.raises(TypeError):
        repo.save_signal_batch("alice", [rows[0], ("broken", None)])
    assert repo.get("alice","signal","new")["revision"] == 1


def test_repeated_projection_can_run_with_another_writer():
    value = dict(mode="swing", close_ms=4000, scan_asof_ms=5000)
    repo.save_signal_batch("alice", [("same", value)])
    repo.save_signal_batch("alice", [("same", value)])
    prior = repo.get("alice", "signal", "same")
    with db._conn() as writer:
        writer.execute("BEGIN IMMEDIATE")
        repo.save_signal_batch("alice", [("same", dict(value, scan_asof_ms=6000))])
    assert repo.get("alice", "signal", "same") == prior
    repo.save_signal_batch("alice", [("same", dict(value, status="expired"))])
    assert repo.get("alice", "signal", "same")["status"] == "expired"
